"""Integration tests for all backend endpoints, auth, lifecycle, and idempotency."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx
import pytest
from codesentinel_contracts import (
    JobStatus,
    RunCancelResponse,
    RunCreateResponse,
    RunResultsResponse,
    RunStatusResponse,
    RunnerClaimResponse,
    RunnerHeartbeatResponse,
    RunnerResultSubmissionResponse,
    TestOutcome,
)
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update

from app.db.models import VerificationRun

pytestmark = pytest.mark.usefixtures("clean_tables")

SHA_1 = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
SHA_2 = "f9e8d7c6b5a4938271605f4e3d2c1b0a9f8e7d6c"


def _create_sample_run(
    client: httpx.Client,
    *,
    commit_sha: str = SHA_1,
    idempotency_key: str | None = None,
) -> dict:
    payload: dict = {
        "repo_url": "https://github.com/example-org/codesentinel-sample",
        "commit_sha": commit_sha,
        "branch": "main",
        "checks_requested": ["pytest", "ruff"],
        "timeout_seconds": 60,
    }
    if idempotency_key is not None:
        payload["idempotency_key"] = idempotency_key
    resp = client.post("/api/v1/runs", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health_endpoint_ok(client: httpx.Client) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}
    assert "X-Request-ID" in resp.headers


def test_create_get_status_and_initial_results(client: httpx.Client) -> None:
    created = _create_sample_run(client, commit_sha=SHA_1.upper())
    parsed_create = RunCreateResponse.model_validate(created)
    assert parsed_create.commit_sha == SHA_1
    assert parsed_create.job_status is JobStatus.QUEUED
    assert parsed_create.test_outcome is TestOutcome.NOT_RUN

    run_id = str(parsed_create.run_id)
    status_resp = client.get(f"/api/v1/runs/{run_id}")
    assert status_resp.status_code == 200
    parsed_status = RunStatusResponse.model_validate(status_resp.json())
    assert parsed_status.run_id == parsed_create.run_id
    assert parsed_status.job_status is JobStatus.QUEUED
    assert parsed_status.test_outcome is TestOutcome.NOT_RUN

    results_resp = client.get(f"/api/v1/runs/{run_id}/results")
    assert results_resp.status_code == 200
    parsed_results = RunResultsResponse.model_validate(results_resp.json())
    assert parsed_results.job_status is JobStatus.QUEUED
    assert parsed_results.test_outcome is TestOutcome.NOT_RUN
    assert parsed_results.checks == []
    assert parsed_results.findings == []


def test_run_creation_idempotency_and_conflict(client: httpx.Client) -> None:
    payload = {
        "repo_url": "https://github.com/example-org/repo",
        "commit_sha": SHA_1,
        "idempotency_key": "create-idem-1",
    }
    r1 = client.post("/api/v1/runs", json=payload)
    assert r1.status_code == 201

    r2 = client.post("/api/v1/runs", json=payload)
    assert r2.status_code == 200
    assert r2.json()["run_id"] == r1.json()["run_id"]

    # Same idempotency key with different commit SHA -> 409 Conflict
    r3 = client.post(
        "/api/v1/runs",
        json={**payload, "commit_sha": SHA_2},
    )
    assert r3.status_code == 409
    assert r3.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_invalid_ids_and_malformed_requests(client: httpx.Client) -> None:
    missing_id = uuid4()
    assert client.get(f"/api/v1/runs/{missing_id}").status_code == 404
    assert client.get(f"/api/v1/runs/{missing_id}/results").status_code == 404
    assert client.post(f"/api/v1/runs/{missing_id}/cancel").status_code == 404

    assert client.get("/api/v1/runs/not-a-uuid").status_code == 422
    assert client.get("/api/v1/runs/not-a-uuid/results").status_code == 422
    assert client.post("/api/v1/runs/not-a-uuid/cancel").status_code == 422

    bad_payloads = [
        {"repo_url": "https://github.com/org/repo", "commit_sha": "abc1234"},
        {"repo_url": "https://user:secret@github.com/org/repo", "commit_sha": SHA_1},
        {"repo_url": "https://github.com/org/repo", "commit_sha": SHA_1, "extra": 1},
    ]
    for bad in bad_payloads:
        resp = client.post("/api/v1/runs", json=bad)
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_runner_authentication_enforcement(
    client: httpx.Client,
    app_factory,
) -> None:
    claim_body = {"runner_id": "runner-01", "capabilities": ["pytest"]}

    assert client.post("/api/v1/runner/claim", json=claim_body).status_code == 401
    assert (
        client.post(
            "/api/v1/runner/claim",
            json=claim_body,
            headers={"Authorization": "Basic dGVzdDp0ZXN0"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/runner/claim",
            json=claim_body,
            headers={"Authorization": "Bearer wrong-token"},
        ).status_code
        == 401
    )

    unconfigured_app = app_factory(runner_auth_token="")
    with TestClient(unconfigured_app) as unconf_client:
        resp = unconf_client.post(
            "/api/v1/runner/claim",
            json=claim_body,
            headers={"Authorization": "Bearer anything"},
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "RUNNER_AUTH_UNCONFIGURED"


def test_full_runner_lifecycle_completed_with_failed_tests_and_idempotency(
    client: httpx.Client,
    runner_headers: dict[str, str],
) -> None:
    empty_claim = client.post(
        "/api/v1/runner/claim",
        json={"runner_id": "runner-01", "capabilities": ["pytest"]},
        headers=runner_headers,
    )
    assert empty_claim.status_code == 200
    assert RunnerClaimResponse.model_validate(empty_claim.json()).claimed is False

    created = _create_sample_run(client, commit_sha=SHA_1)
    run_id = created["run_id"]

    # Second run queued behind first verifies FIFO claim ordering
    second_id = _create_sample_run(client, commit_sha=SHA_2)["run_id"]

    claim_resp = client.post(
        "/api/v1/runner/claim",
        json={"runner_id": "runner-01", "capabilities": ["pytest", "ruff"]},
        headers=runner_headers,
    )
    assert claim_resp.status_code == 200
    claimed = RunnerClaimResponse.model_validate(claim_resp.json())
    assert claimed.claimed is True
    assert claimed.run is not None
    assert str(claimed.run.run_id) == run_id
    assert claimed.run.commit_sha == SHA_1

    # Second runner claims the remaining queued job, not the already-claimed one
    claim_resp_2 = client.post(
        "/api/v1/runner/claim",
        json={"runner_id": "runner-02", "capabilities": ["pytest"]},
        headers=runner_headers,
    )
    claimed_2 = RunnerClaimResponse.model_validate(claim_resp_2.json())
    assert claimed_2.claimed is True
    assert claimed_2.run is not None
    assert str(claimed_2.run.run_id) == second_id

    t_hb = datetime.now(timezone.utc).isoformat()
    hb_resp = client.post(
        f"/api/v1/runner/runs/{run_id}/heartbeat",
        json={
            "runner_id": "runner-01",
            "job_status": "running",
            "timestamp": t_hb,
            "progress_message": "Running pytest",
        },
        headers=runner_headers,
    )
    assert hb_resp.status_code == 200
    parsed_hb = RunnerHeartbeatResponse.model_validate(hb_resp.json())
    assert parsed_hb.job_status is JobStatus.RUNNING
    assert parsed_hb.cancel_requested is False

    # Wrong runner cannot heartbeat
    wrong_hb = client.post(
        f"/api/v1/runner/runs/{run_id}/heartbeat",
        json={
            "runner_id": "runner-02",
            "job_status": "running",
            "timestamp": t_hb,
        },
        headers=runner_headers,
    )
    assert wrong_hb.status_code == 409

    # Backward transition running -> claimed rejected
    back_hb = client.post(
        f"/api/v1/runner/runs/{run_id}/heartbeat",
        json={
            "runner_id": "runner-01",
            "job_status": "claimed",
            "timestamp": t_hb,
        },
        headers=runner_headers,
    )
    assert back_hb.status_code == 409

    t_start = (datetime.now(timezone.utc) - timedelta(seconds=3)).isoformat()
    t_end = datetime.now(timezone.utc).isoformat()
    result_payload = {
        "runner_id": "runner-01",
        "commit_sha": SHA_1,
        "job_status": "completed",
        "test_outcome": "failed",
        "summary": "1 of 2 checks failed.",
        "checks": [
            {"name": "ruff", "outcome": "passed", "duration_ms": 120},
            {
                "name": "pytest",
                "outcome": "failed",
                "duration_ms": 980,
                "message": "1 test failed",
            },
        ],
        "findings": [
            {
                "rule_id": "pytest/assertion-failure",
                "severity": "high",
                "title": "Auth token expiry test failed",
                "message": "Expected 401, got 200",
                "file_path": "tests/test_auth.py",
                "line": 28,
                "column": 5,
            }
        ],
        "logs_excerpt": "FAILED tests/test_auth.py::test_expiry",
        "logs_truncated": False,
        "metrics": {
            "duration_ms": 1100,
            "checks_total": 2,
            "checks_passed": 1,
            "checks_failed": 1,
            "checks_error": 0,
            "findings_count": 1,
        },
        "started_at": t_start,
        "completed_at": t_end,
        "idempotency_key": "submit-attempt-1",
    }

    submit_resp = client.post(
        f"/api/v1/runner/runs/{run_id}/results",
        json=result_payload,
        headers=runner_headers,
    )
    assert submit_resp.status_code == 201
    parsed_submit = RunnerResultSubmissionResponse.model_validate(submit_resp.json())
    assert parsed_submit.accepted is True
    assert parsed_submit.duplicate is False
    assert parsed_submit.job_status is JobStatus.COMPLETED
    assert parsed_submit.test_outcome is TestOutcome.FAILED

    # Idempotent retry returns 200 with duplicate=True
    retry_resp = client.post(
        f"/api/v1/runner/runs/{run_id}/results",
        json=result_payload,
        headers=runner_headers,
    )
    assert retry_resp.status_code == 200
    parsed_retry = RunnerResultSubmissionResponse.model_validate(retry_resp.json())
    assert parsed_retry.duplicate is True

    # Conflicting result resubmission -> 409
    conflict_resp = client.post(
        f"/api/v1/runner/runs/{run_id}/results",
        json={**result_payload, "test_outcome": "passed"},
        headers=runner_headers,
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["error"]["code"] == "RESULT_CONFLICT"

    final_status = RunStatusResponse.model_validate(
        client.get(f"/api/v1/runs/{run_id}").json()
    )
    assert final_status.job_status is JobStatus.COMPLETED
    assert final_status.test_outcome is TestOutcome.FAILED

    final_results = RunResultsResponse.model_validate(
        client.get(f"/api/v1/runs/{run_id}/results").json()
    )
    assert final_results.job_status is JobStatus.COMPLETED
    assert final_results.test_outcome is TestOutcome.FAILED
    assert len(final_results.findings) == 1
    assert final_results.findings[0].finding_id is not None

    cancel_completed = client.post(f"/api/v1/runs/{run_id}/cancel")
    assert cancel_completed.status_code == 409


def test_cancellation_flow_and_runner_awareness(
    client: httpx.Client,
    runner_headers: dict[str, str],
) -> None:
    run_id = _create_sample_run(client, commit_sha=SHA_1)["run_id"]

    claim = client.post(
        "/api/v1/runner/claim",
        json={"runner_id": "runner-01"},
        headers=runner_headers,
    )
    assert claim.status_code == 200

    cancel_resp = client.post(f"/api/v1/runs/{run_id}/cancel")
    assert cancel_resp.status_code == 200
    parsed_cancel = RunCancelResponse.model_validate(cancel_resp.json())
    assert parsed_cancel.job_status is JobStatus.CANCELLED

    assert client.post(f"/api/v1/runs/{run_id}/cancel").status_code == 200

    hb = client.post(
        f"/api/v1/runner/runs/{run_id}/heartbeat",
        json={
            "runner_id": "runner-01",
            "job_status": "running",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        headers=runner_headers,
    )
    assert hb.status_code == 200
    parsed_hb = RunnerHeartbeatResponse.model_validate(hb.json())
    assert parsed_hb.cancel_requested is True
    assert parsed_hb.job_status is JobStatus.CANCELLED

    submit = client.post(
        f"/api/v1/runner/runs/{run_id}/results",
        json={
            "runner_id": "runner-01",
            "commit_sha": SHA_1,
            "job_status": "completed",
            "test_outcome": "passed",
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        headers=runner_headers,
    )
    assert submit.status_code == 409
    assert submit.json()["error"]["code"] == "RUN_CANCELLED"


def test_expired_lease_commit_sha_mismatch_and_bounded_logs(
    app_factory,
    db_engine: Engine,
    runner_headers: dict[str, str],
) -> None:
    app = app_factory(max_log_bytes=1024)
    with TestClient(app) as local_client:
        run_id = _create_sample_run(local_client, commit_sha=SHA_1)["run_id"]
        local_client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "runner-01"},
            headers=runner_headers,
        )

        bad_sha_submit = local_client.post(
            f"/api/v1/runner/runs/{run_id}/results",
            json={
                "runner_id": "runner-01",
                "commit_sha": SHA_2,
                "job_status": "completed",
                "test_outcome": "passed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            headers=runner_headers,
        )
        assert bad_sha_submit.status_code == 409
        assert bad_sha_submit.json()["error"]["code"] == "COMMIT_SHA_MISMATCH"

        with db_engine.begin() as conn:
            conn.execute(
                update(VerificationRun)
                .where(VerificationRun.id == UUID(run_id))
                .values(
                    lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=30)
                )
            )

        expired_hb = local_client.post(
            f"/api/v1/runner/runs/{run_id}/heartbeat",
            json={
                "runner_id": "runner-01",
                "job_status": "running",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            headers=runner_headers,
        )
        assert expired_hb.status_code == 409
        assert expired_hb.json()["error"]["code"] == "LEASE_EXPIRED"

        submit_ok = local_client.post(
            f"/api/v1/runner/runs/{run_id}/results",
            json={
                "runner_id": "runner-01",
                "commit_sha": SHA_1,
                "job_status": "completed",
                "test_outcome": "passed",
                "logs_excerpt": "L" * 3000,
                "logs_truncated": False,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            headers=runner_headers,
        )
        assert submit_ok.status_code == 201
        results = RunResultsResponse.model_validate(
            local_client.get(f"/api/v1/runs/{run_id}/results").json()
        )
        assert results.logs_truncated is True
        assert results.logs_excerpt is not None
        assert len(results.logs_excerpt.encode("utf-8")) <= 1024


def test_canonical_runner_worker_end_to_end_with_real_backend_and_fail_closed_docker(
    client: httpx.Client,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Canonical RunnerApiClient + RunnerWorker integrates cleanly with real /api/v1/runner/* routes."""
    from codesentinel_runner.api_client import RunnerApiClient
    from codesentinel_runner.config import RunnerSettings
    from codesentinel_runner.sandbox import DockerSandboxExecutor, SandboxExecutionResult
    from codesentinel_runner.worker import RunnerWorker
    from codesentinel_runner.workspace import GitWorkspaceManager

    class _TestClientTransport(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if request.url.query:
                path = f"{path}?{request.url.query.decode('ascii')}"
            resp = client.request(
                method=request.method,
                url=path,
                headers=dict(request.headers),
                content=request.content,
            )
            return httpx.Response(
                status_code=resp.status_code,
                headers=dict(resp.headers),
                content=resp.content,
            )

    runner_settings = RunnerSettings(
        RUNNER_ID="canonical-runner-01",
        RUNNER_API_BASE_URL="http://testserver",
        RUNNER_AUTH_TOKEN="test-runner-secret-token-0123456789",
        RUNNER_WORKDIR=tmp_path / "runner-work",
        RUNNER_DOCKER_BIN="nonexistent-docker-binary-for-fail-closed-test",
        _env_file=None,
    )

    # 1. Success path with mocked workspace & sandbox against real backend + PostgreSQL.
    run_1 = _create_sample_run(client, commit_sha=SHA_1)["run_id"]

    class _StubWorkspace(GitWorkspaceManager):
        def clone_and_checkout(self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir, git_auth=None):
            repo_dir.mkdir(parents=True, exist_ok=True)
            (repo_dir / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
            return commit_sha

    class _StubSandbox:
        def execute_check(self, *, run_id, repo_dir, check, timeout_seconds, cancel_event):
            return SandboxExecutionResult(
                check_name=check.name,
                exit_code=0,
                duration_ms=25,
                logs_excerpt=f"{check.name} ok",
                logs_truncated=False,
            )

    api_client = RunnerApiClient(runner_settings, transport=_TestClientTransport())
    try:
        worker = RunnerWorker(
            runner_settings,
            api_client=api_client,
            workspace_manager=_StubWorkspace(tmp_path / "runner-work"),
            sandbox_executor=_StubSandbox(),  # type: ignore[arg-type]
        )
        assert worker.run_once() is True

        status_1 = client.get(f"/api/v1/runs/{run_1}").json()
        assert status_1["job_status"] == "completed"
        assert status_1["test_outcome"] == "passed"
        results_1 = client.get(f"/api/v1/runs/{run_1}/results").json()
        assert len(results_1["checks"]) == 2

        # 2. Real DockerSandboxExecutor fails closed (SANDBOX_UNAVAILABLE) when Docker is absent.
        run_2 = _create_sample_run(client, commit_sha=SHA_2)["run_id"]
        fail_closed_worker = RunnerWorker(
            runner_settings,
            api_client=api_client,
            workspace_manager=_StubWorkspace(tmp_path / "runner-work"),
            sandbox_executor=DockerSandboxExecutor(runner_settings),
        )
        assert fail_closed_worker.run_once() is True

        status_2 = client.get(f"/api/v1/runs/{run_2}").json()
        assert status_2["job_status"] == "failed"
        assert status_2["test_outcome"] == "unverified"
        assert status_2["error_code"] == "SANDBOX_UNAVAILABLE"

        # 3. Failed check outputs extract deterministic findings and persist them to PostgreSQL.
        run_3 = _create_sample_run(client, commit_sha=SHA_1)["run_id"]

        class _FailingStubSandbox:
            def execute_check(self, *, run_id, repo_dir, check, timeout_seconds, cancel_event):
                if check.name == "ruff":
                    return SandboxExecutionResult(
                        check_name="ruff",
                        exit_code=1,
                        duration_ms=15,
                        logs_excerpt="/workspace/src/main.py:7:3: F401 `sys` imported but unused",
                        logs_truncated=False,
                    )
                return SandboxExecutionResult(
                    check_name=check.name,
                    exit_code=1,
                    duration_ms=25,
                    logs_excerpt="tests/test_main.py:12: AssertionError\nFAILED tests/test_main.py::test_fail - AssertionError",
                    logs_truncated=False,
                )

        findings_worker = RunnerWorker(
            runner_settings,
            api_client=api_client,
            workspace_manager=_StubWorkspace(tmp_path / "runner-work"),
            sandbox_executor=_FailingStubSandbox(),  # type: ignore[arg-type]
        )
        assert findings_worker.run_once() is True

        results_3 = client.get(f"/api/v1/runs/{run_3}/results").json()
        assert results_3["job_status"] == "completed"
        assert results_3["test_outcome"] == "failed"
        assert results_3["metrics"]["findings_count"] == len(results_3["findings"]) == 2
        assert {item["rule_id"] for item in results_3["findings"]} == {
            "F401",
            "pytest.test-failure",
        }
    finally:
        api_client.close()
