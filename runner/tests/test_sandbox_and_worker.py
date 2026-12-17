"""Tests for runner polling, auth errors, heartbeats, timeouts, results, and cleanup."""

from __future__ import annotations

import io
import itertools
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from codesentinel_contracts import (
    JobStatus,
    RunnerResultSubmissionRequest,
    TestOutcome,
)

from codesentinel_runner.api_client import RunnerApiClient, RunnerAuthError
from codesentinel_runner.config import RunnerSettings
from codesentinel_runner.detector import SUPPORTED_CHECKS
from codesentinel_runner.sandbox import (
    DockerSandboxExecutor,
    SandboxExecutionResult,
    SandboxUnavailableError,
)
from codesentinel_runner.worker import RunnerWorker
from codesentinel_runner.workspace import GitWorkspaceManager, WorkspaceError

SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def _make_settings(tmp_path: Path, **overrides: Any) -> RunnerSettings:
    defaults: dict[str, Any] = {
        "RUNNER_ID": "runner-test-01",
        "RUNNER_API_BASE_URL": "http://api.test",
        "RUNNER_AUTH_TOKEN": "secret-runner-token-123456",
        "RUNNER_WORKDIR": tmp_path / "work",
        "RUNNER_HEARTBEAT_INTERVAL_SECONDS": 1.0,
        "RUNNER_TIMEOUT_SECONDS": 60,
        "MAX_LOG_BYTES": 2048,
    }
    defaults.update(overrides)
    return RunnerSettings(**defaults)


def _claimed_run_json(run_id: str, checks: list[str] | None = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "claimed": True,
        "run": {
            "run_id": run_id,
            "repo_url": "https://github.com/example-org/sample-repo",
            "commit_sha": SHA,
            "branch": "main",
            "checks_requested": checks if checks is not None else ["pytest"],
            "timeout_seconds": 30,
            "claimed_at": now.isoformat(),
            "lease_expires_at": (now + timedelta(seconds=90)).isoformat(),
        },
    }


def test_job_claiming_empty_and_auth_failure(tmp_path: Path) -> None:
    def empty_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"claimed": False, "run": None})

    settings = _make_settings(tmp_path)
    client = RunnerApiClient(settings, transport=httpx.MockTransport(empty_handler))
    worker = RunnerWorker(settings, api_client=client)
    assert worker.run_once() is False
    worker.close()

    def unauth_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"error": {"code": "UNAUTHORIZED", "message": "Invalid bearer token."}},
        )

    bad_client = RunnerApiClient(settings, transport=httpx.MockTransport(unauth_handler))
    bad_worker = RunnerWorker(settings, api_client=bad_client)
    with pytest.raises(RunnerAuthError):
        bad_worker.run_once()
    bad_worker.close()


def test_worker_completed_with_failed_tests_and_idempotent_retry(
    tmp_path: Path,
) -> None:
    run_id = str(uuid4())
    submitted_payloads: list[dict[str, Any]] = []
    submit_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal submit_attempts
        assert request.headers["Authorization"] == "Bearer secret-runner-token-123456"
        path = request.url.path
        if path == "/api/v1/runner/claim":
            return httpx.Response(200, json=_claimed_run_json(run_id, ["pytest", "ruff"]))
        if path == f"/api/v1/runner/runs/{run_id}/heartbeat":
            return httpx.Response(
                200,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": "running",
                    "cancel_requested": False,
                    "lease_expires_at": (
                        datetime.now(timezone.utc) + timedelta(seconds=90)
                    ).isoformat(),
                },
            )
        if path == f"/api/v1/runner/runs/{run_id}/source-auth":
            return httpx.Response(200, json={"authenticated": False})
        if path == f"/api/v1/runner/runs/{run_id}/results":
            submit_attempts += 1
            body = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(body)
            if submit_attempts == 1:
                return httpx.Response(503, json={"error": {"message": "temporary outage"}})
            return httpx.Response(
                201,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": body["job_status"],
                    "test_outcome": body["test_outcome"],
                    "accepted": True,
                    "duplicate": False,
                    "received_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        raise AssertionError(f"Unexpected path: {path}")

    settings = _make_settings(tmp_path)
    api_client = RunnerApiClient(settings, transport=httpx.MockTransport(handler))

    class FakeWorkspace(GitWorkspaceManager):
        def clone_and_checkout(self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir) -> str:
            repo_dir.mkdir(parents=True, exist_ok=True)
            return commit_sha

    class FakeSandbox(DockerSandboxExecutor):
        def execute_check(self, *, run_id, repo_dir, check, timeout_seconds, cancel_event=None):
            if check.name == "pytest":
                return SandboxExecutionResult(
                    check_name="pytest",
                    exit_code=1,
                    duration_ms=420,
                    logs_excerpt="FAILED tests/test_demo.py::test_fail",
                    logs_truncated=False,
                )
            return SandboxExecutionResult(
                check_name="ruff",
                exit_code=0,
                duration_ms=80,
                logs_excerpt="All checks passed!",
                logs_truncated=False,
            )

    worker = RunnerWorker(
        settings,
        api_client=api_client,
        workspace_manager=FakeWorkspace(settings.workdir),
        sandbox_executor=FakeSandbox(settings),
    )

    assert worker.run_once() is True
    worker.close()

    # Retried with the exact same idempotency_key after 503
    assert submit_attempts == 2
    assert submitted_payloads[0]["idempotency_key"] == submitted_payloads[1]["idempotency_key"]

    validated = RunnerResultSubmissionRequest.model_validate(submitted_payloads[-1])
    assert validated.job_status is JobStatus.COMPLETED
    assert validated.test_outcome is TestOutcome.FAILED
    assert [c.name for c in validated.checks] == ["pytest", "ruff"]
    assert validated.metrics is not None
    assert validated.metrics.checks_passed == 1
    assert validated.metrics.checks_failed == 1

    # Workspace cleaned up completely
    assert not any(settings.workdir.iterdir())


def test_worker_execution_timeout_kills_container_and_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = str(uuid4())
    submitted: list[dict[str, Any]] = []
    removed_containers: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/runner/claim":
            return httpx.Response(200, json=_claimed_run_json(run_id, ["pytest"]))
        if path.endswith("/heartbeat"):
            return httpx.Response(
                200,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": "running",
                    "cancel_requested": False,
                },
            )
        if path.endswith("/source-auth"):
            return httpx.Response(200, json={"authenticated": False})
        if path.endswith("/results"):
            body = json.loads(request.content.decode("utf-8"))
            submitted.append(body)
            return httpx.Response(
                201,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": body["job_status"],
                    "test_outcome": body["test_outcome"],
                    "accepted": True,
                    "duplicate": False,
                    "received_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        raise AssertionError(path)

    settings = _make_settings(tmp_path, RUNNER_TIMEOUT_SECONDS=5)
    api_client = RunnerApiClient(settings, transport=httpx.MockTransport(handler))

    class FakeWorkspace(GitWorkspaceManager):
        def clone_and_checkout(self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir) -> str:
            repo_dir.mkdir(parents=True, exist_ok=True)
            return commit_sha

    class FakePopen:
        def __init__(self, *_args, **_kwargs) -> None:
            self.returncode = None
            self.stdout = io.StringIO("hanging output")

        def poll(self):
            return None

        def kill(self) -> None:
            self.returncode = -9

        def wait(self, timeout=None):
            return self.returncode

    def fake_run(cmd, **_kwargs):
        if "info" in cmd:
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="27.0.0", stderr="")
        if "rm" in cmd and "-f" in cmd:
            removed_containers.append(cmd[-1])
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")
        raise AssertionError(cmd)

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(subprocess, "Popen", FakePopen)

    # Strictly advancing fake clock so sandbox times out fast without freezing threading timers
    clock = itertools.count(start=100.0, step=2.0)
    monkeypatch.setattr("codesentinel_runner.sandbox.time.monotonic", lambda: next(clock))

    worker = RunnerWorker(
        settings,
        api_client=api_client,
        workspace_manager=FakeWorkspace(settings.workdir),
        sandbox_executor=DockerSandboxExecutor(settings),
    )
    assert worker.run_once() is True
    worker.close()

    assert len(removed_containers) == 1
    assert submitted[-1]["job_status"] == "timed_out"
    assert submitted[-1]["test_outcome"] == "error"
    assert submitted[-1]["error_code"] == "EXECUTION_TIMEOUT"
    assert not any(settings.workdir.iterdir())


def test_worker_heartbeat_cancellation_and_failure_cleanup(tmp_path: Path) -> None:
    run_id = str(uuid4())
    submitted: list[dict[str, Any]] = []

    def cancel_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/runner/claim":
            return httpx.Response(200, json=_claimed_run_json(run_id, ["pytest"]))
        if path.endswith("/heartbeat"):
            return httpx.Response(
                200,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": "cancelled",
                    "cancel_requested": True,
                },
            )
        if path.endswith("/source-auth"):
            return httpx.Response(200, json={"authenticated": False})
        if path.endswith("/results"):
            submitted.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(409, json={"error": {"message": "cancelled"}})
        raise AssertionError(path)

    settings = _make_settings(tmp_path)
    api_client = RunnerApiClient(settings, transport=httpx.MockTransport(cancel_handler))
    worker = RunnerWorker(settings, api_client=api_client)
    assert worker.run_once() is True
    worker.close()

    # Must not submit results when heartbeat reports cancellation
    assert submitted == []
    assert not any(settings.workdir.iterdir())


def test_worker_malicious_check_and_sandbox_unavailable_cleanup(tmp_path: Path) -> None:
    run_id = str(uuid4())
    submitted: list[dict[str, Any]] = []

    def make_handler(checks: list[str]):
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/api/v1/runner/claim":
                return httpx.Response(200, json=_claimed_run_json(run_id, checks))
            if path.endswith("/heartbeat"):
                return httpx.Response(
                    200,
                    json={
                        "run_id": run_id,
                        "commit_sha": SHA,
                        "job_status": "running",
                        "cancel_requested": False,
                    },
                )
            if path.endswith("/source-auth"):
                return httpx.Response(200, json={"authenticated": False})
            if path.endswith("/results"):
                body = json.loads(request.content.decode("utf-8"))
                submitted.append(body)
                return httpx.Response(
                    201,
                    json={
                        "run_id": run_id,
                        "commit_sha": SHA,
                        "job_status": body["job_status"],
                        "test_outcome": body["test_outcome"],
                        "accepted": True,
                        "duplicate": False,
                        "received_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
            raise AssertionError(path)
        return handler

    class FakeWorkspace(GitWorkspaceManager):
        def clone_and_checkout(self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir) -> str:
            repo_dir.mkdir(parents=True, exist_ok=True)
            return commit_sha

    # 1. Malicious check input rejected without touching sandbox
    settings = _make_settings(tmp_path)
    worker_bad_cmd = RunnerWorker(
        settings,
        api_client=RunnerApiClient(
            settings, transport=httpx.MockTransport(make_handler(["pytest && id"]))
        ),
        workspace_manager=FakeWorkspace(settings.workdir),
    )
    assert worker_bad_cmd.run_once() is True
    worker_bad_cmd.close()
    assert submitted[-1]["job_status"] == "failed"
    assert submitted[-1]["test_outcome"] == "error"
    assert submitted[-1]["error_code"] == "UNSUPPORTED_CHECK"
    assert not any(settings.workdir.iterdir())

    # 2. Missing Docker fails closed with SANDBOX_UNAVAILABLE + unverified outcome
    settings_no_docker = _make_settings(
        tmp_path, RUNNER_DOCKER_BIN="nonexistent-docker-binary"
    )
    worker_no_docker = RunnerWorker(
        settings_no_docker,
        api_client=RunnerApiClient(
            settings_no_docker, transport=httpx.MockTransport(make_handler(["pytest"]))
        ),
        workspace_manager=FakeWorkspace(settings_no_docker.workdir),
        sandbox_executor=DockerSandboxExecutor(settings_no_docker),
    )
    assert worker_no_docker.run_once() is True
    worker_no_docker.close()
    assert submitted[-1]["job_status"] == "failed"
    assert submitted[-1]["test_outcome"] == "unverified"
    assert submitted[-1]["error_code"] == "SANDBOX_UNAVAILABLE"
    assert not any(settings_no_docker.workdir.iterdir())


def test_worker_clone_failure_submits_error_and_cleans_up(tmp_path: Path) -> None:
    run_id = str(uuid4())
    submitted: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/runner/claim":
            return httpx.Response(200, json=_claimed_run_json(run_id, ["pytest"]))
        if path.endswith("/heartbeat"):
            return httpx.Response(
                200,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": "running",
                    "cancel_requested": False,
                },
            )
        if path.endswith("/source-auth"):
            return httpx.Response(200, json={"authenticated": False})
        if path.endswith("/results"):
            body = json.loads(request.content.decode("utf-8"))
            submitted.append(body)
            return httpx.Response(
                201,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": body["job_status"],
                    "test_outcome": body["test_outcome"],
                    "accepted": True,
                    "duplicate": False,
                    "received_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        raise AssertionError(path)

    class FailingWorkspace(GitWorkspaceManager):
        def clone_and_checkout(self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir) -> str:
            raise WorkspaceError("clone failed", error_code="CLONE_FAILED")

    settings = _make_settings(tmp_path)
    worker = RunnerWorker(
        settings,
        api_client=RunnerApiClient(settings, transport=httpx.MockTransport(handler)),
        workspace_manager=FailingWorkspace(settings.workdir),
    )
    assert worker.run_once() is True
    worker.close()
    assert submitted[-1]["job_status"] == "failed"
    assert submitted[-1]["test_outcome"] == "error"
    assert submitted[-1]["error_code"] == "CLONE_FAILED"
    assert not any(settings.workdir.iterdir())


def test_worker_mid_run_heartbeat_409_aborts_and_skips_submission(
    tmp_path: Path,
) -> None:
    run_id = str(uuid4())
    hb_calls = 0
    submitted: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal hb_calls
        path = request.url.path
        if path == "/api/v1/runner/claim":
            return httpx.Response(200, json=_claimed_run_json(run_id, ["pytest"]))
        if path.endswith("/heartbeat"):
            hb_calls += 1
            if hb_calls == 1:
                return httpx.Response(
                    200,
                    json={
                        "run_id": run_id,
                        "commit_sha": SHA,
                        "job_status": "running",
                        "cancel_requested": False,
                    },
                )
            return httpx.Response(
                409,
                json={"error": {"code": "LEASE_EXPIRED", "message": "Lease expired."}},
            )
        if path.endswith("/source-auth"):
            return httpx.Response(200, json={"authenticated": False})
        if path.endswith("/results"):
            submitted.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(409, json={"error": {"message": "conflict"}})
        raise AssertionError(path)

    class FakeWorkspace(GitWorkspaceManager):
        def clone_and_checkout(self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir) -> str:
            repo_dir.mkdir(parents=True, exist_ok=True)
            return commit_sha

    class SlowFakeSandbox(DockerSandboxExecutor):
        def execute_check(self, *, run_id, repo_dir, check, timeout_seconds, cancel_event=None):
            assert cancel_event is not None
            triggered = cancel_event.wait(timeout=3.0)
            return SandboxExecutionResult(
                check_name=check.name,
                exit_code=None if triggered else 0,
                duration_ms=100,
                logs_excerpt="",
                logs_truncated=False,
                cancelled=triggered,
            )

    settings = _make_settings(tmp_path, RUNNER_HEARTBEAT_INTERVAL_SECONDS=1.0)
    worker = RunnerWorker(
        settings,
        api_client=RunnerApiClient(settings, transport=httpx.MockTransport(handler)),
        workspace_manager=FakeWorkspace(settings.workdir),
        sandbox_executor=SlowFakeSandbox(settings),
    )
    assert worker.run_once() is True
    worker.close()
    assert hb_calls >= 2
    assert submitted == []
    assert not any(settings.workdir.iterdir())
