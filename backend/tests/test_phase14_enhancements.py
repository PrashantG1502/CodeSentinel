"""Integration and security tests for Phase 14 backend enhancements."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from codesentinel_ai import AiAnalysisReport, AiSettings, ResultsAnalyzer, VerifiedFact
from codesentinel_contracts import (
    Finding,
    FindingSeverity,
    JobStatus,
    RunResultsResponse,
    TestOutcome,
)
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.core.security import create_access_token
from app.db.models import FindingRecord, RunAiAnalysis, VerificationRun
from app.db.session import build_session_factory
from app.services import ai_service, runner_service
from tests.conftest import BACKEND_ROOT, JWT_TEST_SECRET


def _utc_iso(dt: datetime | None = None) -> str:
    value = dt or datetime.now(timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


def _sample_run_payload(
    *,
    commit_sha: str = "a" * 40,
    repo_url: str = "https://github.com/org/repo",
    workspace_id: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    payload: dict = {
        "repo_url": repo_url,
        "commit_sha": commit_sha,
        "branch": "main",
        "checks_requested": ["pytest"],
        "timeout_seconds": 60,
    }
    if workspace_id is not None:
        payload["workspace_id"] = workspace_id
    if idempotency_key is not None:
        payload["idempotency_key"] = idempotency_key
    return payload


def _auth_headers_for(
    *,
    user_id: UUID | None = None,
    email: str = "dev@example.com",
    display_name: str = "Dev User",
    workspace_id: UUID | None = None,
    expires_minutes: int = 60,
) -> tuple[UUID, dict[str, str], str]:
    uid = user_id or uuid4()
    token = create_access_token(
        secret=JWT_TEST_SECRET,
        user_id=uid,
        email=email,
        display_name=display_name,
        workspace_id=workspace_id,
        expires_minutes=expires_minutes,
    )
    return uid, {"Authorization": f"Bearer {token}"}, token


def _complete_run_with_findings(
    client: TestClient,
    runner_headers: dict[str, str],
    *,
    commit_sha: str,
    user_headers: dict[str, str] | None = None,
    repo_url: str = "https://github.com/org/repo",
    test_outcome: str = "failed",
    runner_id: str = "runner-phase14",
    findings: list[dict] | None = None,
) -> UUID:
    create_resp = client.post(
        "/api/v1/runs",
        json=_sample_run_payload(commit_sha=commit_sha, repo_url=repo_url),
        headers=user_headers or {},
    )
    assert create_resp.status_code == 201
    run_id = UUID(create_resp.json()["run_id"])

    claim_resp = client.post(
        "/api/v1/runner/claim",
        json={"runner_id": runner_id},
        headers=runner_headers,
    )
    assert claim_resp.status_code == 200
    assert claim_resp.json()["claimed"] is True
    assert claim_resp.json()["run"]["run_id"] == str(run_id)

    now = datetime.now(timezone.utc)
    default_findings = [
        {
            "rule_id": "PYTEST-ASSERT",
            "severity": "high",
            "title": "Assertion failure in test_auth",
            "message": "Expected HTTP 200 but received 401.",
            "file_path": "tests/test_auth.py",
            "line": 18,
            "category": "test-failure",
        }
    ]
    submit_payload = {
        "runner_id": runner_id,
        "commit_sha": commit_sha,
        "job_status": "completed",
        "test_outcome": test_outcome,
        "summary": "1 test failed in sandbox.",
        "checks": [
            {
                "name": "pytest",
                "outcome": test_outcome,
                "duration_ms": 420,
                "message": "pytest finished",
            }
        ],
        "findings": default_findings if findings is None else findings,
        "logs_excerpt": "FAILED tests/test_auth.py::test_login - assert 401 == 200\n",
        "logs_truncated": False,
        "started_at": _utc_iso(now - timedelta(seconds=2)),
        "completed_at": _utc_iso(now),
    }
    submit_resp = client.post(
        f"/api/v1/runner/runs/{run_id}/results",
        json=submit_payload,
        headers=runner_headers,
    )
    assert submit_resp.status_code == 201
    return run_id


def test_list_runs_pagination_and_filtering(
    client: TestClient, runner_headers: dict[str, str]
) -> None:
    """GET /api/v1/runs paginates cleanly and supports status/outcome/repo/commit filters."""
    run_a = _complete_run_with_findings(
        client,
        runner_headers,
        commit_sha="1" * 40,
        repo_url="https://github.com/org/alpha",
        test_outcome="passed",
        findings=[],
    )
    run_b = _complete_run_with_findings(
        client,
        runner_headers,
        commit_sha="2" * 40,
        repo_url="https://github.com/org/beta",
        test_outcome="failed",
    )
    run_c_resp = client.post(
        "/api/v1/runs",
        json=_sample_run_payload(
            commit_sha="3" * 40,
            repo_url="https://github.com/org/beta",
        ),
    )
    assert run_c_resp.status_code == 201
    run_c = UUID(run_c_resp.json()["run_id"])

    page1 = client.get("/api/v1/runs?limit=2&offset=0")
    assert page1.status_code == 200
    body1 = page1.json()
    assert body1["total"] == 3
    assert body1["limit"] == 2
    assert body1["offset"] == 0
    assert body1["has_more"] is True
    assert len(body1["items"]) == 2
    assert [UUID(item["run_id"]) for item in body1["items"]] == [run_c, run_b]

    page2 = client.get("/api/v1/runs?limit=2&offset=2")
    assert page2.status_code == 200
    body2 = page2.json()
    assert body2["has_more"] is False
    assert [UUID(item["run_id"]) for item in body2["items"]] == [run_a]

    filtered = client.get(
        "/api/v1/runs",
        params={
            "job_status": "completed",
            "test_outcome": "failed",
            "repo_url": "https://github.com/org/beta",
            "commit_sha": "2" * 40,
        },
    )
    assert filtered.status_code == 200
    fbody = filtered.json()
    assert fbody["total"] == 1
    assert fbody["items"][0]["run_id"] == str(run_b)


def test_persistent_findings_and_patch_triage_workflow(
    client: TestClient, runner_headers: dict[str, str]
) -> None:
    """Runner findings persist in findings table and support accept/dismiss/fix triage."""
    run_id = _complete_run_with_findings(
        client,
        runner_headers,
        commit_sha="4" * 40,
        test_outcome="failed",
    )

    # Contract /results response remains unchanged.
    results_resp = client.get(f"/api/v1/runs/{run_id}/results")
    assert results_resp.status_code == 200
    results_json = results_resp.json()
    assert len(results_json["findings"]) == 1
    finding_id = results_json["findings"][0]["finding_id"]

    # Normalized findings endpoint exposes triage state & provenance.
    list_resp = client.get(f"/api/v1/runs/{run_id}/findings?include_ai=false")
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["finding_id"] == finding_id
    assert items[0]["status"] == "open"
    assert items[0]["source"] == "runner"
    assert items[0]["is_ai_generated"] is False
    assert items[0]["verified_fact"] is True

    patch_accept = client.patch(
        f"/api/v1/findings/{finding_id}",
        json={"status": "accepted", "resolution_note": "Confirmed regression."},
    )
    assert patch_accept.status_code == 200
    assert patch_accept.json()["status"] == "accepted"
    assert patch_accept.json()["resolution_note"] == "Confirmed regression."
    assert patch_accept.json()["resolved_at"] is not None

    patch_dismiss = client.patch(
        f"/api/v1/findings/{finding_id}",
        json={"status": "dismissed", "resolution_note": "Handled elsewhere."},
    )
    assert patch_dismiss.status_code == 200
    assert patch_dismiss.json()["status"] == "dismissed"

    missing_patch = client.patch(
        f"/api/v1/findings/{uuid4()}",
        json={"status": "accepted"},
    )
    assert missing_patch.status_code == 404

    invalid_patch = client.patch(
        f"/api/v1/findings/{finding_id}",
        json={"status": "accepted", "extra_field": "blocked"},
    )
    assert invalid_patch.status_code == 422


def test_background_ai_analysis_preserves_verified_facts_and_handles_errors(
    app_factory, runner_headers: dict[str, str], monkeypatch
) -> None:
    """AI completion adds grounded suggestions separately; AI failures never mutate run facts."""

    class _FakeAnalyzer:
        def __init__(self) -> None:
            self.settings = AiSettings(AI_PROVIDER="openai", AI_MODEL="demo-model")

        def analyze(self, results: RunResultsResponse) -> AiAnalysisReport:
            return AiAnalysisReport(
                run_id=results.run_id,
                commit_sha=results.commit_sha,
                job_status=results.job_status,
                test_outcome=results.test_outcome,
                analysis_status="completed",
                provider="openai",
                model="demo-model",
                summary="[AI Suggestion] Verify login status assertion against cookie auth.",
                verified_facts=[
                    VerifiedFact(
                        source="check",
                        summary="pytest reported failed outcome",
                        evidence="tests/test_auth.py reported failed status in runner output.",
                        file_path="tests/test_auth.py",
                        line=18,
                    )
                ],
                findings=[
                    Finding(
                        finding_id=uuid4(),
                        rule_id="AI-AUTH-HINT",
                        severity=FindingSeverity.MEDIUM,
                        title="[AI Suggestion] Check expected HTTP status in test_auth",
                        message="Logs show 401 vs 200 in tests/test_auth.py.",
                        file_path="tests/test_auth.py",
                        line=18,
                        suggestion="Ensure test user token fixture is passed to client.",
                        category="ai-suggestion",
                    )
                ],
                rejected_ungrounded_count=1,
            )

    monkeypatch.setattr(ai_service, "ResultsAnalyzer", lambda settings=None: _FakeAnalyzer())
    app = app_factory(ai_enabled=True)
    with TestClient(app) as local_client:
        run_id = _complete_run_with_findings(
            local_client, runner_headers, commit_sha="5" * 40, test_outcome="failed"
        )

        ai_resp = local_client.get(f"/api/v1/runs/{run_id}/ai-analysis")
        assert ai_resp.status_code == 200
        ai_data = ai_resp.json()
        assert ai_data["analysis_status"] == "completed"
        assert ai_data["rejected_ungrounded_count"] == 1
        assert len(ai_data["verified_facts"]) == 1
        assert ai_data["verified_facts"][0]["source"] == "check"
        assert ai_data["verified_facts"][0]["file_path"] == "tests/test_auth.py"
        assert len(ai_data["ai_findings"]) == 1
        assert ai_data["ai_findings"][0]["is_ai_generated"] is True
        assert ai_data["ai_findings"][0]["verified_fact"] is False

        # Runner results endpoint preserves runner facts and does not mix in AI findings.
        results_resp = local_client.get(f"/api/v1/runs/{run_id}/results")
        assert results_resp.status_code == 200
        assert len(results_resp.json()["findings"]) == 1
        assert results_resp.json()["findings"][0]["rule_id"] == "PYTEST-ASSERT"

        # Now verify provider crash degrades safely without breaking the completed run.
        class _BrokenAnalyzer:
            def __init__(self) -> None:
                self.settings = AiSettings(AI_PROVIDER="openai", AI_MODEL="demo-model")

            def analyze(self, results: RunResultsResponse) -> AiAnalysisReport:
                raise RuntimeError("Upstream AI timeout")

        monkeypatch.setattr(
            ai_service, "ResultsAnalyzer", lambda settings=None: _BrokenAnalyzer()
        )
        run_id_2 = _complete_run_with_findings(
            local_client, runner_headers, commit_sha="6" * 40, test_outcome="passed", findings=[]
        )
        status_2 = local_client.get(f"/api/v1/runs/{run_id_2}")
        assert status_2.status_code == 200
        assert status_2.json()["job_status"] == "completed"
        assert status_2.json()["test_outcome"] == "passed"

        ai_degraded = local_client.get(f"/api/v1/runs/{run_id_2}/ai-analysis")
        assert ai_degraded.status_code == 200
        assert ai_degraded.json()["analysis_status"] == "degraded"
        assert "RuntimeError" in ai_degraded.json()["diagnostic_note"]


def test_jwt_auth_ownership_and_honest_oauth_handling(
    app_factory, runner_headers: dict[str, str]
) -> None:
    """Strict JWT/cookie ownership blocks anonymous and cross-user access; unconfigured OAuth returns 503."""
    app = app_factory(auth_required=True)
    ws_a = uuid4()
    ws_b = uuid4()
    user_a_id, user_a_headers, user_a_token = _auth_headers_for(
        email="alice@example.com", display_name="Alice", workspace_id=ws_a
    )
    _, user_b_headers, _ = _auth_headers_for(
        email="bob@example.com", display_name="Bob", workspace_id=ws_b
    )

    with TestClient(app) as local_client:
        # Anonymous blocked when auth_required=True.
        assert local_client.get("/api/v1/runs").status_code == 401
        assert (
            local_client.post(
                "/api/v1/runs",
                json=_sample_run_payload(commit_sha="7" * 40),
            ).status_code
            == 401
        )
        assert local_client.get("/api/v1/auth/me").status_code == 401

        # Cookie auth works cleanly on /api/v1/auth/me and logout clears it.
        cookie_resp = local_client.get(
            "/api/v1/auth/me", cookies={"cs_session": user_a_token}
        )
        assert cookie_resp.status_code == 200
        assert cookie_resp.json()["user_id"] == str(user_a_id)
        assert cookie_resp.json()["email"] == "alice@example.com"

        logout_resp = local_client.post("/api/v1/auth/logout")
        assert logout_resp.status_code == 204

        # Expired token is rejected cleanly.
        _, expired_headers, _ = _auth_headers_for(expires_minutes=-5)
        assert local_client.get("/api/v1/auth/me", headers=expired_headers).status_code == 401

        # Honest OAuth provider reporting when credentials are not configured.
        providers_resp = local_client.get(
            "/api/v1/auth/providers", headers=user_a_headers
        )
        assert providers_resp.status_code == 200
        assert providers_resp.json()["providers"] == {"google": False, "github": False}
        assert local_client.get("/api/v1/auth/google").status_code == 503
        assert local_client.get("/api/v1/auth/github").status_code == 503

        # User A creates and finishes a run; User B is denied across all endpoints.
        run_id = _complete_run_with_findings(
            local_client,
            runner_headers,
            commit_sha="8" * 40,
            user_headers=user_a_headers,
            test_outcome="failed",
        )
        assert local_client.get(f"/api/v1/runs/{run_id}", headers=user_a_headers).status_code == 200
        assert local_client.get(f"/api/v1/runs/{run_id}/ai-analysis", headers=user_a_headers).status_code == 200
        assert local_client.get(f"/api/v1/runs/{run_id}", headers=user_b_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{run_id}/results", headers=user_b_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{run_id}/findings", headers=user_b_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{run_id}/ai-analysis", headers=user_b_headers).status_code == 403
        assert local_client.post(f"/api/v1/runs/{run_id}/cancel", headers=user_b_headers).status_code == 403

        # User B's run list does not leak User A's runs.
        bob_list = local_client.get("/api/v1/runs", headers=user_b_headers)
        assert bob_list.status_code == 200
        assert bob_list.json()["total"] == 0

        # User B cannot mutate User A's finding.
        alice_findings = local_client.get(
            f"/api/v1/runs/{run_id}/findings", headers=user_a_headers
        ).json()["items"]
        finding_id = alice_findings[0]["finding_id"]
        assert (
            local_client.patch(
                f"/api/v1/findings/{finding_id}",
                json={"status": "dismissed"},
                headers=user_b_headers,
            ).status_code
            == 403
        )
        assert (
            local_client.patch(
                f"/api/v1/findings/{finding_id}",
                json={"status": "accepted"},
                headers=user_a_headers,
            ).status_code
            == 200
        )


def test_oauth_start_redirect_and_invalid_state_rejected(app_factory) -> None:
    """When OAuth client credentials exist, real authorize URL redirects cleanly and rejects tampered state."""
    app = app_factory(
        google_client_id="demo-google-client-id",
        google_client_secret="demo-google-client-secret",
    )
    with TestClient(app) as local_client:
        start_resp = local_client.get(
            "/api/v1/auth/google", follow_redirects=False
        )
        assert start_resp.status_code == 302
        location = start_resp.headers["location"]
        assert location.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
        assert "demo-google-client-id" in location

        bad_cb = local_client.get(
            "/api/v1/auth/google/callback?code=fake&state=tampered.state"
        )
        assert bad_cb.status_code == 401


def test_stale_lease_sweeper_recovers_expired_claims(
    app_factory, runner_headers: dict[str, str]
) -> None:
    """Expired claimed/running leases transition safely to timed_out on sweep."""
    app = app_factory(stale_lease_sweep_enabled=True)
    with TestClient(app) as local_client:
        create_resp = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="9" * 40),
        )
        assert create_resp.status_code == 201
        run_id = UUID(create_resp.json()["run_id"])

        claim_resp = local_client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "runner-stale"},
            headers=runner_headers,
        )
        assert claim_resp.status_code == 200
        assert claim_resp.json()["claimed"] is True

        # Force lease_expires_at into the past directly in DB.
        session_factory = app.state.session_factory
        with session_factory() as session:
            run = session.execute(
                select(VerificationRun).where(VerificationRun.id == run_id)
            ).scalar_one()
            run.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=120)
            session.commit()

        # Next runner claim automatically sweeps stale leases.
        claim_next = local_client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "runner-healthy"},
            headers=runner_headers,
        )
        assert claim_next.status_code == 200
        assert claim_next.json()["claimed"] is False

        status_resp = local_client.get(f"/api/v1/runs/{run_id}")
        assert status_resp.status_code == 200
        body = status_resp.json()
        assert body["job_status"] == "timed_out"
        assert body["test_outcome"] == "error"
        assert body["error_code"] == "LEASE_EXPIRED"


def test_rate_limiting_and_secret_safety(app_factory) -> None:
    """API rate limiting returns 429 + Retry-After and secrets never leak in responses."""
    app = app_factory(rate_limit_enabled=True, rate_limit_requests=3, rate_limit_window_seconds=60)
    with TestClient(app) as local_client:
        for _ in range(3):
            resp = local_client.get("/api/v1/runs")
            assert resp.status_code == 200
            assert resp.headers["X-RateLimit-Limit"] == "3"

        blocked = local_client.get("/api/v1/runs")
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
        assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert JWT_TEST_SECRET not in blocked.text

        # Health probe remains exempt from rate limiting.
        assert local_client.get("/health").status_code == 200


@pytest.mark.postgres
def test_phase14_alembic_upgrade_downgrade_postgres(
    live_postgres_url: str, db_engine
) -> None:
    """Verify migration 0002 downgrades and upgrades cleanly on live PostgreSQL."""
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    alembic_cfg.set_main_option(
        "sqlalchemy.url", live_postgres_url.replace("%", "%%")
    )

    command.downgrade(alembic_cfg, "20261214_0001")
    tables_after_down = set(inspect(db_engine).get_table_names())
    assert "findings" not in tables_after_down
    assert "run_ai_analyses" not in tables_after_down

    command.upgrade(alembic_cfg, "head")
    tables_after_up = set(inspect(db_engine).get_table_names())
    assert {"findings", "run_ai_analyses", "verification_runs", "run_results"} <= tables_after_up
