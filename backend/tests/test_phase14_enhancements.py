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
from codesentinel_contracts.limits import MAX_TITLE_LENGTH
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.models import FindingRecord, RunAiAnalysis, RunResult, User, VerificationRun, Workspace
from app.db.session import build_session_factory
from app.services import ai_service, findings_service, runner_service
from backend.tests.conftest import BACKEND_ROOT, JWT_TEST_SECRET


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


def test_background_ai_persistence_failure_preserves_results_and_reports_status(
    app_factory, runner_headers: dict[str, str], monkeypatch, caplog
) -> None:
    """AI persistence failures roll back safely, preserve runner facts, and report failed status."""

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
                summary="[AI Suggestion] Verify login status assertion.",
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
                        title="[AI Suggestion] Check HTTP status",
                        message="Logs show 401 vs 200 in tests/test_auth.py.",
                        file_path="tests/test_auth.py",
                        line=18,
                        suggestion="Ensure test user token fixture is passed.",
                        category="ai-suggestion",
                    )
                ],
                rejected_ungrounded_count=0,
            )

    secret_token = "sk-test-secret-leak-check-1234567890"
    real_persist = findings_service.persist_ai_analysis

    def _failing_persist(db, *, run_id, report, now=None):
        # Stage an uncommitted AI row to verify rollback clears partial writes cleanly.
        db.add(
            RunAiAnalysis(
                run_id=run_id,
                analysis_status="completed",
                provider=report.provider,
                model=report.model,
                summary="Uncommitted partial row",
                verified_facts=[],
                rejected_ungrounded_count=0,
            )
        )
        raise SQLAlchemyError(f"DB write failed with Bearer {secret_token}")

    monkeypatch.setattr(ai_service, "ResultsAnalyzer", lambda settings=None: _FakeAnalyzer())
    monkeypatch.setattr(findings_service, "persist_ai_analysis", _failing_persist)

    app = app_factory(ai_enabled=True)
    with TestClient(app) as local_client:
        with caplog.at_level("WARNING"):
            run_id = _complete_run_with_findings(
                local_client, runner_headers, commit_sha="a" * 40, test_outcome="failed"
            )

        # Genuinely pending queued run has no AI analysis yet (404).
        pending_resp = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="9" * 40),
        )
        assert pending_resp.status_code == 201
        pending_run_id = pending_resp.json()["run_id"]
        assert local_client.get(f"/api/v1/runs/{pending_run_id}/ai-analysis").status_code == 404
        assert local_client.post(f"/api/v1/runs/{pending_run_id}/cancel").status_code == 200

        # Committed run status, runner results, and runner findings remain intact.
        status_resp = local_client.get(f"/api/v1/runs/{run_id}")
        assert status_resp.status_code == 200
        assert status_resp.json()["job_status"] == "completed"
        assert status_resp.json()["test_outcome"] == "failed"

        results_resp = local_client.get(f"/api/v1/runs/{run_id}/results")
        assert results_resp.status_code == 200
        assert len(results_resp.json()["findings"]) == 1
        assert results_resp.json()["findings"][0]["rule_id"] == "PYTEST-ASSERT"

        findings_resp = local_client.get(f"/api/v1/runs/{run_id}/findings")
        assert findings_resp.status_code == 200
        assert findings_resp.json()["total"] == 1
        assert findings_resp.json()["items"][0]["source"] == "runner"
        assert findings_resp.json()["items"][0]["verified_fact"] is True

        # Persistence failure is distinguishable from pending (404) and provider degraded ("degraded").
        ai_resp = local_client.get(f"/api/v1/runs/{run_id}/ai-analysis")
        assert ai_resp.status_code == 200
        ai_data = ai_resp.json()
        assert ai_data["analysis_status"] == "failed"
        assert ai_data["ai_findings"] == []
        assert len(ai_data["verified_facts"]) == 1
        assert "SQLAlchemyError" in (ai_data["diagnostic_note"] or "")
        assert secret_token not in (ai_data["diagnostic_note"] or "")

        # Diagnostic warning logged without exposing the secret token.
        joined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
        assert str(run_id) in joined_logs
        assert "SQLAlchemyError" in joined_logs
        assert secret_token not in joined_logs

        # If fallback failure-marker persistence also fails, stay honest (404) and do not crash.
        def _failing_fallback(*args, **kwargs):
            raise SQLAlchemyError("Database unreachable")

        monkeypatch.setattr(findings_service, "persist_ai_analysis_failure", _failing_fallback)
        caplog.clear()
        with caplog.at_level("WARNING"):
            run_id_total_fail = _complete_run_with_findings(
                local_client, runner_headers, commit_sha="b" * 40, test_outcome="failed"
            )

        assert local_client.get(f"/api/v1/runs/{run_id_total_fail}").json()["job_status"] == "completed"
        assert len(local_client.get(f"/api/v1/runs/{run_id_total_fail}/findings").json()["items"]) == 1
        assert local_client.get(f"/api/v1/runs/{run_id_total_fail}/ai-analysis").status_code == 404
        fallback_logs = "\n".join(rec.getMessage() for rec in caplog.records)
        assert "could not be persisted" in fallback_logs

    monkeypatch.setattr(findings_service, "persist_ai_analysis", real_persist)


def test_ai_persistence_failure_does_not_overwrite_existing_analysis(
    app_factory, db_engine, runner_headers: dict[str, str], monkeypatch
) -> None:
    """A subsequent persistence failure must preserve any previously persisted AI analysis."""

    class _InitialAnalyzer:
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
                summary="Initial grounded analysis.",
                verified_facts=[
                    VerifiedFact(
                        source="check",
                        summary="pytest failed",
                        evidence="tests/test_auth.py failed",
                        file_path="tests/test_auth.py",
                        line=18,
                    )
                ],
                findings=[
                    Finding(
                        finding_id=uuid4(),
                        rule_id="AI-INITIAL-HINT",
                        severity=FindingSeverity.MEDIUM,
                        title="[AI Suggestion] Initial hint",
                        message="Observed assertion mismatch.",
                        file_path="tests/test_auth.py",
                        line=18,
                        suggestion="Check expected status code.",
                        category="ai-suggestion",
                    )
                ],
                rejected_ungrounded_count=1,
                diagnostic_note="Initial diagnostic note.",
            )

    monkeypatch.setattr(ai_service, "ResultsAnalyzer", lambda settings=None: _InitialAnalyzer())
    app = app_factory(ai_enabled=True)
    with TestClient(app) as local_client:
        run_id = _complete_run_with_findings(
            local_client, runner_headers, commit_sha="c" * 40, test_outcome="failed"
        )

        before_resp = local_client.get(f"/api/v1/runs/{run_id}/ai-analysis")
        assert before_resp.status_code == 200
        before = before_resp.json()
        assert before["analysis_status"] == "completed"
        assert len(before["ai_findings"]) == 1

        # Direct call to persist_ai_analysis_failure must leave the existing record untouched.
        with Session(db_engine) as session:
            findings_service.persist_ai_analysis_failure(
                session,
                run_id=run_id,
                provider="noop",
                model="fallback-model",
                diagnostic_note="Should not overwrite existing analysis.",
                verified_facts=[],
                now=datetime.now(timezone.utc) + timedelta(minutes=5),
            )

        # Retry via run_ai_analysis_on_session whose persist_ai_analysis fails must also preserve it.
        def _failing_retry_persist(*args, **kwargs):
            raise SQLAlchemyError("Retry write failed")

        monkeypatch.setattr(findings_service, "persist_ai_analysis", _failing_retry_persist)
        with Session(db_engine) as session:
            retry_result = ai_service.run_ai_analysis_on_session(
                session, run_id=run_id, analyzer=_InitialAnalyzer()
            )
            assert retry_result is None

        after_resp = local_client.get(f"/api/v1/runs/{run_id}/ai-analysis")
        assert after_resp.status_code == 200
        after = after_resp.json()
        assert after == before


def _seed_workspace(
    db_engine,
    *,
    workspace_id: UUID | None = None,
    owner_user_id: UUID | None = None,
    owner_email: str | None = None,
    owner_name: str = "Workspace Owner",
    slug: str | None = None,
) -> UUID:
    ws_id = workspace_id or uuid4()
    with Session(db_engine) as session:
        if owner_user_id is not None:
            existing_user = session.get(User, owner_user_id)
            if existing_user is None:
                session.add(
                    User(
                        id=owner_user_id,
                        email=(owner_email or f"{owner_user_id}@example.com").lower(),
                        display_name=owner_name,
                    )
                )
                session.flush()
        session.add(
            Workspace(
                id=ws_id,
                owner_user_id=owner_user_id,
                name=f"Workspace {ws_id}",
                slug=slug or f"ws-{ws_id}",
            )
        )
        session.commit()
    return ws_id


def test_jwt_auth_ownership_and_honest_oauth_handling(
    app_factory, db_engine, runner_headers: dict[str, str]
) -> None:
    """Strict JWT/cookie ownership blocks anonymous and cross-user access; unconfigured OAuth returns 503."""
    app = app_factory(auth_required=True)
    ws_a = uuid4()
    ws_b = uuid4()
    user_a_id, user_a_headers, user_a_token = _auth_headers_for(
        email="alice@example.com", display_name="Alice", workspace_id=ws_a
    )
    user_b_id, user_b_headers, _ = _auth_headers_for(
        email="bob@example.com", display_name="Bob", workspace_id=ws_b
    )
    _seed_workspace(
        db_engine,
        workspace_id=ws_a,
        owner_user_id=user_a_id,
        owner_email="alice@example.com",
        owner_name="Alice",
    )
    _seed_workspace(
        db_engine,
        workspace_id=ws_b,
        owner_user_id=user_b_id,
        owner_email="bob@example.com",
        owner_name="Bob",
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
    live_postgres_url: str, db_engine, clean_tables: None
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


def test_finding_title_length_boundaries_and_schema_alignment(
    client: TestClient, runner_headers: dict[str, str]
) -> None:
    """Findings accept 200- and 256-char titles, match ORM column width, and reject >256."""
    assert FindingRecord.__table__.c.title.type.length == MAX_TITLE_LENGTH == 256

    title_200 = "A" * 200
    title_256 = "B" * 256
    run_id = _complete_run_with_findings(
        client,
        runner_headers,
        commit_sha="f" * 40,
        test_outcome="failed",
        findings=[
            {
                "rule_id": "PYTEST-200",
                "severity": "medium",
                "title": title_200,
                "message": "200-character finding title check.",
                "file_path": "tests/test_titles.py",
                "line": 10,
            },
            {
                "rule_id": "PYTEST-256",
                "severity": "high",
                "title": title_256,
                "message": "256-character finding title check.",
                "file_path": "tests/test_titles.py",
                "line": 20,
            },
        ],
    )

    findings_resp = client.get(f"/api/v1/runs/{run_id}/findings?include_ai=false")
    assert findings_resp.status_code == 200
    titles = [item["title"] for item in findings_resp.json()["items"]]
    assert title_200 in titles
    assert title_256 in titles

    results_resp = client.get(f"/api/v1/runs/{run_id}/results")
    assert results_resp.status_code == 200
    result_titles = [item["title"] for item in results_resp.json()["findings"]]
    assert title_200 in result_titles
    assert title_256 in result_titles

    # A title exceeding MAX_TITLE_LENGTH (256) must be rejected cleanly with 422.
    create_resp = client.post(
        "/api/v1/runs",
        json=_sample_run_payload(commit_sha="e" * 40),
    )
    assert create_resp.status_code == 201
    over_run_id = create_resp.json()["run_id"]
    claim_resp = client.post(
        "/api/v1/runner/claim",
        json={"runner_id": "runner-title-limit"},
        headers=runner_headers,
    )
    assert claim_resp.status_code == 200
    assert claim_resp.json()["run"]["run_id"] == over_run_id

    over_submit = client.post(
        f"/api/v1/runner/runs/{over_run_id}/results",
        json={
            "runner_id": "runner-title-limit",
            "commit_sha": "e" * 40,
            "job_status": "completed",
            "test_outcome": "failed",
            "findings": [
                {
                    "rule_id": "PYTEST-257",
                    "severity": "high",
                    "title": "C" * (MAX_TITLE_LENGTH + 1),
                    "message": "Over-limit title should be rejected by contract validation.",
                    "file_path": "tests/test_titles.py",
                    "line": 30,
                }
            ],
            "completed_at": _utc_iso(),
        },
        headers=runner_headers,
    )
    assert over_submit.status_code == 422
    assert over_submit.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unowned_run_idor_and_workspace_unauth_protection(
    app_factory, db_engine, runner_headers: dict[str, str]
) -> None:
    """Enforce ownership consistently across all run and finding endpoints (P0.2.1)."""
    app = app_factory(auth_required=False)
    _, user_a_headers, _ = _auth_headers_for(
        email="usera@example.com", display_name="User A"
    )
    _, user_b_headers, _ = _auth_headers_for(
        email="userb@example.com", display_name="User B"
    )

    with TestClient(app) as local_client:
        # 1. Create an unowned, workspace-less completed run (dev-mode anonymous run).
        unowned_completed_id = _complete_run_with_findings(
            local_client,
            runner_headers,
            commit_sha="1" * 40,
            user_headers=None,
            test_outcome="failed",
        )
        unowned_findings = local_client.get(
            f"/api/v1/runs/{unowned_completed_id}/findings"
        ).json()["items"]
        unowned_finding_id = unowned_findings[0]["finding_id"]

        # Create an unowned, workspace-less queued run for cancel tests.
        queued_unowned_resp = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="2" * 40),
        )
        assert queued_unowned_resp.status_code == 201
        unowned_queued_id = UUID(queued_unowned_resp.json()["run_id"])

        # Authenticated User A cannot read, cancel, or triage findings on unowned runs.
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}", headers=user_a_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}/results", headers=user_a_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}/findings", headers=user_a_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}/ai-analysis", headers=user_a_headers).status_code == 403
        assert local_client.post(f"/api/v1/runs/{unowned_queued_id}/cancel", headers=user_a_headers).status_code == 403
        assert (
            local_client.patch(
                f"/api/v1/findings/{unowned_finding_id}",
                json={"status": "dismissed"},
                headers=user_a_headers,
            ).status_code
            == 403
        )

        # Dev-mode unauthenticated access to unowned, workspace-less runs still works.
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}").status_code == 200
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}/results").status_code == 200
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}/findings").status_code == 200
        assert local_client.get(f"/api/v1/runs/{unowned_completed_id}/ai-analysis").status_code == 200
        assert (
            local_client.patch(
                f"/api/v1/findings/{unowned_finding_id}",
                json={"status": "accepted"},
            ).status_code
            == 200
        )
        assert local_client.post(f"/api/v1/runs/{unowned_queued_id}/cancel").status_code == 200

        # 2. Unowned workspace-linked run: unauthenticated access must be rejected (401).
        ws_id = _seed_workspace(db_engine)
        now = datetime.now(timezone.utc)
        ws_completed_id = uuid4()
        ws_finding_id = uuid4()
        ws_queued_id = uuid4()
        with Session(db_engine) as session:
            session.add(
                VerificationRun(
                    id=ws_completed_id,
                    workspace_id=ws_id,
                    owner_user_id=None,
                    repo_url="https://github.com/org/repo",
                    commit_sha="3" * 40,
                    request_fingerprint="a" * 64,
                    job_status="completed",
                    test_outcome="failed",
                    completed_at=now,
                )
            )
            session.add(
                RunResult(
                    run_id=ws_completed_id,
                    runner_id="runner-ws-unauth",
                    commit_sha="3" * 40,
                    job_status="completed",
                    test_outcome="failed",
                    checks=[],
                    findings=[
                        {
                            "finding_id": str(ws_finding_id),
                            "rule_id": "PYTEST-WS",
                            "severity": "medium",
                            "title": "Workspace-linked unowned finding",
                            "message": "Should not be accessible anonymously.",
                            "file_path": "tests/test_ws.py",
                            "line": 5,
                        }
                    ],
                    submission_digest="b" * 64,
                    completed_at=now,
                    received_at=now,
                )
            )
            session.add(
                FindingRecord(
                    id=ws_finding_id,
                    run_id=ws_completed_id,
                    rule_id="PYTEST-WS",
                    severity="medium",
                    title="Workspace-linked unowned finding",
                    message="Should not be accessible anonymously.",
                    file_path="tests/test_ws.py",
                    line=5,
                    status="open",
                    source="runner",
                    is_ai_generated=False,
                    verified_fact=True,
                )
            )
            session.add(
                RunAiAnalysis(
                    run_id=ws_completed_id,
                    analysis_status="skipped",
                    provider="noop",
                    summary="Skipped",
                    verified_facts=[],
                    rejected_ungrounded_count=0,
                )
            )
            session.commit()

        assert local_client.get(f"/api/v1/runs/{ws_completed_id}").status_code == 401
        assert local_client.get(f"/api/v1/runs/{ws_completed_id}/results").status_code == 401
        assert local_client.get(f"/api/v1/runs/{ws_completed_id}/findings").status_code == 401
        assert local_client.get(f"/api/v1/runs/{ws_completed_id}/ai-analysis").status_code == 401
        assert (
            local_client.patch(
                f"/api/v1/findings/{ws_finding_id}",
                json={"status": "dismissed"},
            ).status_code
            == 401
        )

        # 3. User B owned run: User A is rejected (403) while User B retains full access.
        user_b_run_id = _complete_run_with_findings(
            local_client,
            runner_headers,
            commit_sha="5" * 40,
            user_headers=user_b_headers,
            test_outcome="failed",
        )
        user_b_queued_resp = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="6" * 40),
            headers=user_b_headers,
        )
        assert user_b_queued_resp.status_code == 201
        user_b_queued_id = UUID(user_b_queued_resp.json()["run_id"])
        user_b_finding_id = local_client.get(
            f"/api/v1/runs/{user_b_run_id}/findings",
            headers=user_b_headers,
        ).json()["items"][0]["finding_id"]

        assert local_client.get(f"/api/v1/runs/{user_b_run_id}", headers=user_a_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{user_b_run_id}/results", headers=user_a_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{user_b_run_id}/findings", headers=user_a_headers).status_code == 403
        assert local_client.get(f"/api/v1/runs/{user_b_run_id}/ai-analysis", headers=user_a_headers).status_code == 403
        assert local_client.post(f"/api/v1/runs/{user_b_queued_id}/cancel", headers=user_a_headers).status_code == 403
        assert (
            local_client.patch(
                f"/api/v1/findings/{user_b_finding_id}",
                json={"status": "dismissed"},
                headers=user_a_headers,
            ).status_code
            == 403
        )

        # Legitimate owner User B access works across all endpoints.
        assert local_client.get(f"/api/v1/runs/{user_b_run_id}", headers=user_b_headers).status_code == 200
        assert local_client.get(f"/api/v1/runs/{user_b_run_id}/results", headers=user_b_headers).status_code == 200
        assert local_client.get(f"/api/v1/runs/{user_b_run_id}/findings", headers=user_b_headers).status_code == 200
        assert local_client.get(f"/api/v1/runs/{user_b_run_id}/ai-analysis", headers=user_b_headers).status_code == 200
        assert (
            local_client.patch(
                f"/api/v1/findings/{user_b_finding_id}",
                json={"status": "accepted"},
                headers=user_b_headers,
            ).status_code
            == 200
        )
        assert local_client.post(f"/api/v1/runs/{user_b_queued_id}/cancel", headers=user_b_headers).status_code == 200

        # Queued workspace-linked unowned run cannot be cancelled anonymously.
        with Session(db_engine) as session:
            session.add(
                VerificationRun(
                    id=ws_queued_id,
                    workspace_id=ws_id,
                    owner_user_id=None,
                    repo_url="https://github.com/org/repo",
                    commit_sha="4" * 40,
                    request_fingerprint="c" * 64,
                    job_status="queued",
                    test_outcome="not_run",
                )
            )
            session.commit()
        assert local_client.post(f"/api/v1/runs/{ws_queued_id}/cancel").status_code == 401

    # 4. When auth_required=True, fail-closed blocks unauthenticated AND User A on unowned runs.
    strict_app = app_factory(auth_required=True)
    with TestClient(strict_app) as strict_client:
        # Insert an unowned run directly in DB so strict auth_required=True can be tested on it.
        with Session(db_engine) as session:
            unowned_row = VerificationRun(
                repo_url="https://github.com/org/repo",
                commit_sha="7" * 40,
                request_fingerprint="f" * 64,
            )
            session.add(unowned_row)
            session.commit()
            strict_unowned_id = unowned_row.id

        assert strict_client.get(f"/api/v1/runs/{strict_unowned_id}").status_code == 401
        assert strict_client.get(f"/api/v1/runs/{strict_unowned_id}", headers=user_a_headers).status_code == 403
        assert strict_client.post(f"/api/v1/runs/{strict_unowned_id}/cancel", headers=user_a_headers).status_code == 403


def test_list_runs_anonymous_excludes_workspace_and_owned_runs(
    app_factory, db_engine
) -> None:
    """Anonymous dev-mode listing only includes unowned, workspace-less runs (P0.2.1)."""
    app = app_factory(auth_required=False)
    _, user_a_headers, _ = _auth_headers_for(
        email="list-a@example.com", display_name="List User A"
    )
    _, user_b_headers, _ = _auth_headers_for(
        email="list-b@example.com", display_name="List User B"
    )
    ws_id = _seed_workspace(db_engine)
    ws_unowned_id = uuid4()

    with TestClient(app) as local_client:
        # 1. Unowned, workspace-less run (should appear in anonymous listing).
        public_unowned_id = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="a" * 40),
        ).json()["run_id"]

        # 2. Pre-existing unowned, workspace-linked run (must NOT appear in anonymous listing).
        with Session(db_engine) as session:
            session.add(
                VerificationRun(
                    id=ws_unowned_id,
                    workspace_id=ws_id,
                    owner_user_id=None,
                    repo_url="https://github.com/org/repo",
                    commit_sha="b" * 40,
                    request_fingerprint="d" * 64,
                )
            )
            session.commit()

        # 3. Authenticated User A and User B runs (must NOT appear in anonymous or cross-user listings).
        user_a_run_id = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="c" * 40),
            headers=user_a_headers,
        ).json()["run_id"]
        user_b_run_id = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="d" * 40),
            headers=user_b_headers,
        ).json()["run_id"]

        anon_list = local_client.get("/api/v1/runs")
        assert anon_list.status_code == 200
        anon_ids = [item["run_id"] for item in anon_list.json()["items"]]
        assert anon_ids == [public_unowned_id]
        assert anon_list.json()["total"] == 1
        assert str(ws_unowned_id) not in anon_ids
        assert user_a_run_id not in anon_ids
        assert user_b_run_id not in anon_ids

        # Explicit workspace_id filter must be rejected anonymously (401).
        anon_ws_filtered = local_client.get(f"/api/v1/runs?workspace_id={ws_id}")
        assert anon_ws_filtered.status_code == 401

        # Authenticated users see strictly their own runs.
        user_a_list = local_client.get("/api/v1/runs", headers=user_a_headers)
        assert user_a_list.status_code == 200
        assert [item["run_id"] for item in user_a_list.json()["items"]] == [user_a_run_id]
        assert user_a_list.json()["total"] == 1

        user_b_list = local_client.get("/api/v1/runs", headers=user_b_headers)
        assert user_b_list.status_code == 200
        assert [item["run_id"] for item in user_b_list.json()["items"]] == [user_b_run_id]
        assert user_b_list.json()["total"] == 1

    # Strict auth_required=True continues to reject anonymous listing.
    strict_app = app_factory(auth_required=True)
    with TestClient(strict_app) as strict_client:
        assert strict_client.get("/api/v1/runs").status_code == 401


def test_workspace_ownership_enforcement_and_oauth_validation(
    app_factory, db_engine
) -> None:
    """Enforce DB-backed Workspace.owner_user_id checks on create_run and list_runs (P0.2.2)."""
    app = app_factory(auth_required=False)
    user_a_id = uuid4()
    user_b_id = uuid4()
    ws_a_id = _seed_workspace(
        db_engine,
        owner_user_id=user_a_id,
        owner_email="ws-a@example.com",
        owner_name="WS User A",
    )
    ws_a_second_id = _seed_workspace(
        db_engine,
        owner_user_id=user_a_id,
        owner_email="ws-a@example.com",
        owner_name="WS User A",
    )
    ws_b_id = _seed_workspace(
        db_engine,
        owner_user_id=user_b_id,
        owner_email="ws-b@example.com",
        owner_name="WS User B",
    )
    ws_unowned_id = _seed_workspace(db_engine, owner_user_id=None)
    nonexistent_ws_id = uuid4()

    # OAuth-style tokens omit workspace_id claim (workspace_id=None).
    _, oauth_a_headers, _ = _auth_headers_for(
        user_id=user_a_id,
        email="ws-a@example.com",
        display_name="WS User A",
        workspace_id=None,
    )
    # Token-pinned User A carries workspace_id=ws_a_id.
    _, pinned_a_headers, _ = _auth_headers_for(
        user_id=user_a_id,
        email="ws-a@example.com",
        display_name="WS User A",
        workspace_id=ws_a_id,
    )
    # Tampered/unverified JWT workspace claims.
    _, fake_ws_b_headers, _ = _auth_headers_for(
        user_id=user_a_id,
        email="ws-a@example.com",
        display_name="WS User A",
        workspace_id=ws_b_id,
    )
    _, missing_ws_claim_headers, _ = _auth_headers_for(
        user_id=user_a_id,
        email="ws-a@example.com",
        display_name="WS User A",
        workspace_id=nonexistent_ws_id,
    )

    with TestClient(app) as local_client:
        # 1. Anonymous workspace attachment & query rejected with 401.
        assert (
            local_client.post(
                "/api/v1/runs",
                json=_sample_run_payload(commit_sha="1" * 40, workspace_id=str(ws_a_id)),
            ).status_code
            == 401
        )
        assert local_client.get(f"/api/v1/runs?workspace_id={ws_a_id}").status_code == 401

        # 2. Nonexistent workspace rejected with 404 on create and list.
        assert (
            local_client.post(
                "/api/v1/runs",
                json=_sample_run_payload(
                    commit_sha="2" * 40, workspace_id=str(nonexistent_ws_id)
                ),
                headers=oauth_a_headers,
            ).status_code
            == 404
        )
        assert (
            local_client.get(
                f"/api/v1/runs?workspace_id={nonexistent_ws_id}",
                headers=oauth_a_headers,
            ).status_code
            == 404
        )

        # 3. User A (both pinned and OAuth-style workspace_id=None) cannot attach or query User B's or unowned workspace -> 403.
        for hdrs in (pinned_a_headers, oauth_a_headers):
            for forbidden_ws in (ws_b_id, ws_unowned_id):
                assert (
                    local_client.post(
                        "/api/v1/runs",
                        json=_sample_run_payload(
                            commit_sha="3" * 40, workspace_id=str(forbidden_ws)
                        ),
                        headers=hdrs,
                    ).status_code
                    == 403
                )
                assert (
                    local_client.get(
                        f"/api/v1/runs?workspace_id={forbidden_ws}",
                        headers=hdrs,
                    ).status_code
                    == 403
                )

        # Token pinned to ws_a_id cannot attach or query ws_a_second_id even if owned by User A.
        assert (
            local_client.post(
                "/api/v1/runs",
                json=_sample_run_payload(
                    commit_sha="4" * 40, workspace_id=str(ws_a_second_id)
                ),
                headers=pinned_a_headers,
            ).status_code
            == 403
        )
        assert (
            local_client.get(
                f"/api/v1/runs?workspace_id={ws_a_second_id}",
                headers=pinned_a_headers,
            ).status_code
            == 403
        )

        # 4. Inherited JWT workspace_id claims without explicit payload.workspace_id must be validated against DB.
        assert (
            local_client.post(
                "/api/v1/runs",
                json=_sample_run_payload(commit_sha="5" * 40),
                headers=fake_ws_b_headers,
            ).status_code
            == 403
        )
        assert (
            local_client.post(
                "/api/v1/runs",
                json=_sample_run_payload(commit_sha="6" * 40),
                headers=missing_ws_claim_headers,
            ).status_code
            == 404
        )

        # 5. User A attaches runs to their own workspaces and lists strictly runs in that workspace.
        run_ws_a_resp = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="7" * 40, workspace_id=str(ws_a_id)),
            headers=oauth_a_headers,
        )
        assert run_ws_a_resp.status_code == 201
        run_ws_a_id = run_ws_a_resp.json()["run_id"]

        run_ws_a2_resp = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(
                commit_sha="8" * 40, workspace_id=str(ws_a_second_id)
            ),
            headers=oauth_a_headers,
        )
        assert run_ws_a2_resp.status_code == 201
        run_ws_a2_id = run_ws_a2_resp.json()["run_id"]

        run_no_ws_resp = local_client.post(
            "/api/v1/runs",
            json=_sample_run_payload(commit_sha="9" * 40),
            headers=oauth_a_headers,
        )
        assert run_no_ws_resp.status_code == 201
        run_no_ws_id = run_no_ws_resp.json()["run_id"]

        ws_a_list = local_client.get(
            f"/api/v1/runs?workspace_id={ws_a_id}", headers=oauth_a_headers
        )
        assert ws_a_list.status_code == 200
        assert [item["run_id"] for item in ws_a_list.json()["items"]] == [run_ws_a_id]
        assert ws_a_list.json()["total"] == 1
        assert run_ws_a2_id not in [item["run_id"] for item in ws_a_list.json()["items"]]
        assert run_no_ws_id not in [item["run_id"] for item in ws_a_list.json()["items"]]
