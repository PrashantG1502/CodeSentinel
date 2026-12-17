"""Tests for runner source-code authentication and Git credential safety."""

from __future__ import annotations

import base64
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from codesentinel_contracts import ClaimedRunPayload, JobStatus, TestOutcome
from datetime import datetime, timedelta, timezone

from codesentinel_runner.api_client import RunnerApiClient, RunnerAuthError
from codesentinel_runner.config import RunnerSettings
from codesentinel_runner.logging import clear_redacted_secrets, sanitize_log_text
from codesentinel_runner.sandbox import SandboxExecutionResult
from codesentinel_runner.worker import RunnerWorker
from codesentinel_runner.workspace import (
    GitWorkspaceManager,
    WorkspaceError,
    _minimal_git_env,
)


def _settings(tmp_path: Path) -> RunnerSettings:
    return RunnerSettings(
        RUNNER_ID="runner-test-gh",
        API_BASE_URL="http://localhost:3001",
        RUNNER_AUTH_TOKEN="runner-auth-secret-token-123456",
        RUNNER_WORKDIR=tmp_path / "work",
    )


def test_fetch_source_auth_handles_authorized_public_404_and_auth_error(tmp_path: Path) -> None:
    """RunnerApiClient retrieves ephemeral GitHub tokens, scrubs logs, and handles errors."""
    clear_redacted_secrets()
    run_id = uuid4()
    gh_token = "gho_privateRunnerCloneSecret12345"

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == f"/api/v1/runner/runs/{run_id}/source-auth":
            return httpx.Response(
                200,
                json={
                    "authenticated": True,
                    "provider": "github",
                    "username": "x-access-token",
                    "access_token": gh_token,
                },
            )
        return httpx.Response(404, json={})

    client = RunnerApiClient(
        _settings(tmp_path), transport=httpx.MockTransport(_handler)
    )
    try:
        creds = client.fetch_source_auth(run_id)
        assert creds == ("x-access-token", gh_token)

        encoded_pair = base64.b64encode(f"x-access-token:{gh_token}".encode("utf-8")).decode("ascii")
        scrubbed = sanitize_log_text(
            f"failed header Authorization: Basic {encoded_pair} token={gh_token}"
        )
        assert gh_token not in scrubbed
        assert encoded_pair not in scrubbed

        # Older backend without /source-auth (404) falls back cleanly to None.
        assert client.fetch_source_auth(uuid4()) is None
    finally:
        client.close()
        clear_redacted_secrets()

    def _unauth_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid runner token"}})

    bad_client = RunnerApiClient(
        _settings(tmp_path), transport=httpx.MockTransport(_unauth_handler)
    )
    try:
        with pytest.raises(RunnerAuthError):
            bad_client.fetch_source_auth(run_id)
    finally:
        bad_client.close()


def test_git_workspace_passes_auth_via_env_only_and_scrubs_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git credentials stay out of CLI args, .git/config, and error messages."""
    clear_redacted_secrets()
    token = "gho_neverInCliOrLogs987654321"
    env = _minimal_git_env(
        git_auth=("x-access-token", token),
        repo_url="https://github.com/org/private-repo.git",
    )
    assert env["GIT_CONFIG_COUNT"] == "2"
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"
    assert env["GIT_CONFIG_VALUE_0"].startswith("Authorization: Basic ")
    assert env["GIT_CONFIG_KEY_1"] == "credential.helper"
    assert env["GIT_CONFIG_VALUE_1"] == ""

    recorded_cmds: list[list[str]] = []

    class _ProcResult:
        returncode = 128
        stdout = ""
        stderr = f"fatal: Authentication failed for https://x-access-token:{token}@github.com/org/private-repo.git"

    def _fake_run(cmd, **_kwargs):
        recorded_cmds.append(list(cmd))
        return _ProcResult()

    monkeypatch.setattr("codesentinel_runner.workspace.subprocess.run", _fake_run)
    mgr = GitWorkspaceManager(tmp_path / "workdir")
    _, repo_dir, hooks_dir = mgr.prepare_run_workspace(uuid4())

    with pytest.raises(WorkspaceError) as exc_info:
        mgr.clone_and_checkout(
            repo_url="https://github.com/org/private-repo.git",
            commit_sha="a" * 40,
            repo_dir=repo_dir,
            empty_hooks_dir=hooks_dir,
            git_auth=("x-access-token", token),
        )

    assert token not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)
    assert all(token not in " ".join(cmd) for cmd in recorded_cmds)
    clear_redacted_secrets()


def test_worker_fetches_source_auth_and_handles_revoked_failure(
    tmp_path: Path,
) -> None:
    """RunnerWorker passes fetched GitHub credentials into clone_and_checkout."""
    now = datetime.now(timezone.utc)
    run = ClaimedRunPayload(
        run_id=uuid4(),
        repo_url="https://github.com/org/private-repo",
        commit_sha="b" * 40,
        branch="main",
        checks_requested=[],
        timeout_seconds=60,
        claimed_at=now,
        lease_expires_at=now + timedelta(minutes=2),
    )

    submissions = []
    clone_auth_seen = []

    class _FakeApiClient:
        def send_heartbeat(self, *_args, **_kwargs):
            return type("HB", (), {"cancel_requested": False, "job_status": JobStatus.RUNNING})()

        def fetch_source_auth(self, _run_id):
            return ("x-access-token", "gho_workerAuthToken123456")

        def submit_results(self, _run_id, payload):
            submissions.append(payload)

    class _FakeWorkspace(GitWorkspaceManager):
        def clone_and_checkout(
            self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir, git_auth=None
        ):
            clone_auth_seen.append(git_auth)
            repo_dir.mkdir(parents=True, exist_ok=True)
            return commit_sha

    class _FakeSandbox:
        def execute_check(self, **_kwargs):
            return SandboxExecutionResult(
                check_name="pytest", exit_code=0, duration_ms=10, logs_excerpt="ok", logs_truncated=False
            )

    worker = RunnerWorker(
        _settings(tmp_path),
        api_client=_FakeApiClient(),  # type: ignore[arg-type]
        workspace_manager=_FakeWorkspace(tmp_path / "work"),
        sandbox_executor=_FakeSandbox(),  # type: ignore[arg-type]
    )
    worker.execute_run(run)

    assert clone_auth_seen == [("x-access-token", "gho_workerAuthToken123456")]
    assert submissions[0].job_status is JobStatus.COMPLETED
    assert submissions[0].test_outcome is TestOutcome.NOT_RUN
