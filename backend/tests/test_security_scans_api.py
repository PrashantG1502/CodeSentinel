"""Integration tests for /api/v1/security/scans endpoints and posture scoring."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, encrypt_provider_token
from app.db.models import FindingRecord, GitHubConnection, RunResult, User, VerificationRun, utc_now
from app.services import github_service


def test_security_scan_create_list_detail_and_unverified_sandbox_unavailable(
    app_factory,
    db_engine,
    monkeypatch,
) -> None:
    app = app_factory(auth_required=True)
    settings = app.state.settings
    jwt_secret = settings.jwt_secret.get_secret_value()

    with Session(db_engine) as db_session:
        owner = User(email="sec-owner@example.com", display_name="Sec Owner", auth_provider="github")
        other = User(email="sec-other@example.com", display_name="Sec Other", auth_provider="github")
        db_session.add_all([owner, other])
        db_session.flush()

        db_session.add(
            GitHubConnection(
                user_id=owner.id,
                github_user_id="99001",
                github_login="sec-owner",
                encrypted_access_token=encrypt_provider_token(
                    plaintext="ghp_sec_token_12345",
                    secret=settings.get_github_token_encryption_secret(),
                ),
                scopes=["repo"],
            )
        )
        db_session.commit()
        owner_id, owner_email, owner_name = owner.id, owner.email, owner.display_name
        other_id, other_email, other_name = other.id, other.email, other.display_name

    owner_token = create_access_token(
        secret=jwt_secret, user_id=owner_id, email=owner_email, display_name=owner_name
    )
    other_token = create_access_token(
        secret=jwt_secret, user_id=other_id, email=other_email, display_name=other_name
    )

    pinned_sha = "d" * 40
    monkeypatch.setattr(
        github_service,
        "verify_repository_access",
        lambda **kwargs: SimpleNamespace(
            owner="acme",
            name="payment-service",
            html_url="https://github.com/acme/payment-service",
            default_branch="main",
        ),
    )
    monkeypatch.setattr(
        github_service,
        "resolve_commit_sha_for_repo",
        lambda **kwargs: (pinned_sha, "main"),
    )

    with TestClient(app) as client:
        # Unauthenticated rejected
        assert client.post("/api/v1/security/scans", json={"owner": "acme", "repo": "payment-service"}).status_code == 401

        # Authenticated without GitHub connection rejected
        no_gh = client.post(
            "/api/v1/security/scans",
            json={"owner": "acme", "repo": "payment-service"},
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert no_gh.status_code == 403

        # Authorized scan creation
        created = client.post(
            "/api/v1/security/scans",
            json={
                "owner": "acme",
                "repo": "payment-service",
                "checks_requested": ["ruff_security", "secret_scan"],
            },
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert created.status_code == 201
        run_id = created.json()["run_id"]
        assert created.json()["commit_sha"] == pinned_sha

        # IDOR protection on detail
        assert (
            client.get(
                f"/api/v1/security/scans/{run_id}",
                headers={"Authorization": f"Bearer {other_token}"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/security/scans/{uuid4()}",
                headers={"Authorization": f"Bearer {owner_token}"},
            ).status_code
            == 404
        )

        # Simulate SANDBOX_UNAVAILABLE failure -> posture must remain unverified
        with Session(db_engine) as db_session:
            run_row = db_session.get(VerificationRun, run_id)
            assert run_row is not None
            run_row.job_status = "failed"
            run_row.test_outcome = "error"
            run_row.error_code = "SANDBOX_UNAVAILABLE"
            run_row.error_message = "Docker daemon unreachable"
            db_session.commit()

        unverified_detail = client.get(
            f"/api/v1/security/scans/{run_id}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert unverified_detail.status_code == 200
        body = unverified_detail.json()
        assert body["posture"]["status"] == "unverified"
        assert body["posture"]["score"] is None
        assert all(s["status"] == "unavailable" for s in body["scanners"])

        # Now simulate completed scan with 1 high ruff_security finding + passed secret_scan
        with Session(db_engine) as db_session:
            run_row = db_session.get(VerificationRun, run_id)
            assert run_row is not None
            run_row.job_status = "completed"
            run_row.test_outcome = "failed"
            run_row.error_code = None
            run_row.error_message = None
            run_row.completed_at = utc_now()
            db_session.add(
                RunResult(
                    run_id=run_row.id,
                    runner_id="sec-runner-1",
                    commit_sha=pinned_sha,
                    job_status="completed",
                    test_outcome="failed",
                    summary="1 security finding",
                    checks=[
                        {"name": "ruff_security", "outcome": "failed", "duration_ms": 120, "message": "1 finding"},
                        {"name": "secret_scan", "outcome": "passed", "duration_ms": 80, "message": "0 secrets"},
                    ],
                    findings=[],
                    logs_excerpt="ruff/S603",
                    logs_truncated=False,
                    submission_idempotency_key="sec-sub-1",
                    submission_digest="sec-dig-1",
                    started_at=utc_now(),
                    completed_at=utc_now(),
                )
            )
            db_session.add(
                FindingRecord(
                    run_id=run_row.id,
                    rule_id="ruff/S603",
                    severity="high",
                    title="ruff/S603: subprocess call",
                    message="subprocess call without shell=False",
                    file_path="app/exec.py",
                    line=14,
                    category="security",
                    status="open",
                    source="runner",
                )
            )
            db_session.commit()

        scored_detail = client.get(
            f"/api/v1/security/scans/{run_id}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert scored_detail.status_code == 200
        scored = scored_detail.json()
        assert scored["posture"]["status"] == "scored"
        assert scored["posture"]["score"] == 85
        assert scored["posture"]["executed_scanners"] == 2
        assert len(scored["findings"]) == 1
        assert scored["findings"][0]["rule_id"] == "ruff/S603"

        listed = client.get(
            "/api/v1/security/scans",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["severity_counts"]["high"] == 1
