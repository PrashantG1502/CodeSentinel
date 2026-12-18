"""Integration tests for candidate patch lifecycle, approval gate, and comparison."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.models import FindingRecord, RunResult, User, VerificationRun, utc_now


def _seed_baseline_run(db_session: Session, *, owner_id) -> tuple[VerificationRun, FindingRecord]:
    run = VerificationRun(
        owner_user_id=owner_id,
        repo_url="https://github.com/acme/payment-service",
        commit_sha="e" * 40,
        branch="main",
        checks_requested=["pytest", "ruff"],
        request_fingerprint=f"fp-{uuid4()}",
        job_status="completed",
        test_outcome="failed",
        completed_at=utc_now(),
    )
    db_session.add(run)
    db_session.flush()

    finding = FindingRecord(
        run_id=run.id,
        rule_id="ruff/F401",
        severity="medium",
        title="Unused import os",
        message="`os` imported but unused",
        file_path="app/webhook.py",
        line=1,
        status="open",
        source="runner",
    )
    db_session.add(finding)
    db_session.add(
        RunResult(
            run_id=run.id,
            runner_id="base-runner",
            commit_sha=run.commit_sha,
            job_status="completed",
            test_outcome="failed",
            summary="1 failed",
            checks=[
                {"name": "pytest", "outcome": "passed", "duration_ms": 100, "message": "ok"},
                {"name": "ruff", "outcome": "failed", "duration_ms": 50, "message": "F401"},
            ],
            findings=[],
            logs_excerpt="F401",
            logs_truncated=False,
            submission_idempotency_key=f"sub-{uuid4()}",
            submission_digest=f"dig-{uuid4()}",
            started_at=utc_now(),
            completed_at=utc_now(),
        )
    )
    db_session.commit()
    return run, finding


def test_patch_lifecycle_approval_gate_claim_and_comparison(
    app_factory,
    db_engine,
    runner_headers,
) -> None:
    app = app_factory(auth_required=True)
    settings = app.state.settings
    jwt_secret = settings.jwt_secret.get_secret_value()

    with Session(db_engine) as db_session:
        owner = User(email="patch-owner@example.com", display_name="Owner", auth_provider="github")
        other = User(email="patch-other@example.com", display_name="Other", auth_provider="github")
        db_session.add_all([owner, other])
        db_session.flush()
        run, finding = _seed_baseline_run(db_session, owner_id=owner.id)
        owner_id, owner_email, owner_name = owner.id, owner.email, owner.display_name
        other_id, other_email, other_name = other.id, other.email, other.display_name
        run_id, finding_id = run.id, finding.id

    owner_token = create_access_token(
        secret=jwt_secret, user_id=owner_id, email=owner_email, display_name=owner_name
    )
    other_token = create_access_token(
        secret=jwt_secret, user_id=other_id, email=other_email, display_name=other_name
    )
    valid_diff = "--- a/app/webhook.py\n+++ b/app/webhook.py\n@@ -1 +0,0 @@\n-import os\n"

    with TestClient(app) as client:
        # Unsafe diff rejected
        unsafe = client.post(
            f"/api/v1/runs/{run_id}/patches",
            json={"title": "Unsafe", "unified_diff": "--- a/../evil.py\n+++ b/../evil.py\n"},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert unsafe.status_code == 422

        # Unauthenticated / non-owner rejected
        assert (
            client.post(
                f"/api/v1/runs/{run_id}/patches",
                json={"title": "Fix", "unified_diff": valid_diff},
            ).status_code
            == 401
        )
        assert (
            client.post(
                f"/api/v1/runs/{run_id}/patches",
                json={"title": "Fix", "unified_diff": valid_diff},
                headers={"Authorization": f"Bearer {other_token}"},
            ).status_code
            == 403
        )

        # Propose valid patch
        created = client.post(
            f"/api/v1/runs/{run_id}/patches",
            json={
                "title": "Remove unused import os",
                "unified_diff": valid_diff,
                "finding_id": str(finding_id),
            },
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert created.status_code == 201
        patch = created.json()
        patch_id = patch["patch_id"]
        assert patch["status"] == "proposed"

        # Cannot verify before human approval
        unapproved_verify = client.post(
            f"/api/v1/patches/{patch_id}/verify",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert unapproved_verify.status_code == 409

        # Wrong diff_digest rejected
        bad_digest = client.post(
            f"/api/v1/patches/{patch_id}/decision",
            json={"decision": "approve", "diff_digest": "0" * 64},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert bad_digest.status_code == 409

        # Human approval succeeds
        approved = client.post(
            f"/api/v1/patches/{patch_id}/decision",
            json={
                "decision": "approve",
                "diff_digest": patch["diff_digest"],
                "decision_note": "Reviewed diff cleanly",
            },
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"
        assert approved.json()["decided_by_user_id"] == str(owner_id)

        # Stale re-decision rejected
        assert (
            client.post(
                f"/api/v1/patches/{patch_id}/decision",
                json={"decision": "reject", "diff_digest": patch["diff_digest"]},
                headers={"Authorization": f"Bearer {owner_token}"},
            ).status_code
            == 409
        )

        # Queue candidate verification
        verifying = client.post(
            f"/api/v1/patches/{patch_id}/verify",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert verifying.status_code == 200
        assert verifying.json()["status"] == "verifying"
        cand_run_id = verifying.json()["candidate_run_id"]
        assert cand_run_id is not None

        # Duplicate verify rejected
        assert (
            client.post(
                f"/api/v1/patches/{patch_id}/verify",
                headers={"Authorization": f"Bearer {owner_token}"},
            ).status_code
            == 409
        )

        # Runner claim receives candidate_patch_diff
        claim_resp = client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "patch-runner", "capabilities": ["pytest", "ruff"]},
            headers=runner_headers,
        )
        assert claim_resp.status_code == 200
        assert claim_resp.json()["claimed"] is True
        assert claim_resp.json()["run"]["run_id"] == cand_run_id
        assert claim_resp.json()["run"]["candidate_patch_diff"] == valid_diff.strip()

        # Case A: SANDBOX_UNAVAILABLE -> must stay blocked / unverified (never fixed!)
        with Session(db_engine) as db_session:
            cand_row = db_session.get(VerificationRun, cand_run_id)
            assert cand_row is not None
            cand_row.job_status = "failed"
            cand_row.test_outcome = "error"
            cand_row.error_code = "SANDBOX_UNAVAILABLE"
            db_session.commit()

        blocked_comp = client.get(
            f"/api/v1/patches/{patch_id}/comparison",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert blocked_comp.status_code == 200
        assert blocked_comp.json()["overall_verdict"] == "unverified"
        assert blocked_comp.json()["patch"]["status"] == "blocked"
        assert blocked_comp.json()["finding_deltas"][0]["classification"] == "unverified"

        # Case B: Valid completed candidate run where ruff passes -> fixed & verified!
        with Session(db_engine) as db_session:
            cand_row = db_session.get(VerificationRun, cand_run_id)
            assert cand_row is not None
            cand_row.job_status = "completed"
            cand_row.test_outcome = "passed"
            cand_row.error_code = None
            cand_row.completed_at = utc_now()
            db_session.add(
                RunResult(
                    run_id=cand_row.id,
                    runner_id="patch-runner",
                    commit_sha=cand_row.commit_sha,
                    job_status="completed",
                    test_outcome="passed",
                    summary="All checks passed",
                    checks=[
                        {"name": "pytest", "outcome": "passed", "duration_ms": 90, "message": "ok"},
                        {"name": "ruff", "outcome": "passed", "duration_ms": 40, "message": "ok"},
                    ],
                    findings=[],
                    logs_excerpt="ok",
                    logs_truncated=False,
                    submission_idempotency_key="cand-sub-1",
                    submission_digest="cand-dig-1",
                    started_at=utc_now(),
                    completed_at=utc_now(),
                )
            )
            db_session.commit()

        fixed_comp = client.get(
            f"/api/v1/patches/{patch_id}/comparison",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert fixed_comp.status_code == 200
        assert fixed_comp.json()["overall_verdict"] == "fixed"
        assert fixed_comp.json()["patch"]["status"] == "verified"
        assert fixed_comp.json()["finding_deltas"][0]["classification"] == "fixed"


def test_incomplete_candidate_check_never_marks_finding_fixed(
    app_factory,
    db_engine,
) -> None:
    app = app_factory(auth_required=False)
    with Session(db_engine) as db_session:
        run, _finding = _seed_baseline_run(db_session, owner_id=None)
        run_id = run.id

    valid_diff = "--- a/app/webhook.py\n+++ b/app/webhook.py\n@@ -1 +0,0 @@\n-import os\n"
    with TestClient(app) as client:
        patch = client.post(
            f"/api/v1/runs/{run_id}/patches",
            json={"title": "Remove os", "unified_diff": valid_diff},
        ).json()
        patch_id = patch["patch_id"]
        client.post(
            f"/api/v1/patches/{patch_id}/decision",
            json={"decision": "approve", "diff_digest": patch["diff_digest"]},
        )
        ver = client.post(f"/api/v1/patches/{patch_id}/verify").json()
        cand_run_id = ver["candidate_run_id"]

        # Candidate run completed pytest only; ruff was not_run -> ruff/F401 must NOT be marked fixed!
        with Session(db_engine) as db_session:
            cand_row = db_session.get(VerificationRun, cand_run_id)
            assert cand_row is not None
            cand_row.job_status = "completed"
            cand_row.test_outcome = "passed"
            cand_row.completed_at = utc_now()
            db_session.add(
                RunResult(
                    run_id=cand_row.id,
                    runner_id="patch-runner",
                    commit_sha=cand_row.commit_sha,
                    job_status="completed",
                    test_outcome="passed",
                    summary="pytest passed only",
                    checks=[{"name": "pytest", "outcome": "passed", "duration_ms": 80, "message": "ok"}],
                    findings=[],
                    logs_excerpt="ok",
                    logs_truncated=False,
                    submission_idempotency_key="cand-inc-1",
                    submission_digest="cand-inc-dig-1",
                    started_at=utc_now(),
                    completed_at=utc_now(),
                )
            )
            db_session.commit()

        comp = client.get(f"/api/v1/patches/{patch_id}/comparison")
        assert comp.status_code == 200
        assert comp.json()["overall_verdict"] == "unverified"
        assert comp.json()["finding_deltas"][0]["classification"] == "unverified"
