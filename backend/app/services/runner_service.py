"""Service logic for runner job claiming, heartbeats, and result submission."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID, uuid4

from codesentinel_contracts import (
    ClaimedRunPayload,
    JobStatus,
    RunnerClaimRequest,
    RunnerClaimResponse,
    RunnerHeartbeatRequest,
    RunnerHeartbeatResponse,
    RunnerResultSubmissionRequest,
    RunnerResultSubmissionResponse,
    TestOutcome,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError
from app.core.security import decrypt_provider_token
from app.db.models import CandidatePatch, GeneratedTest, GitHubConnection, RunResult, VerificationRun, utc_now
from app.schemas import RunnerSourceAuthResponse
from app.services import findings_service, github_service
from app.services.runs_service import compute_payload_digest, get_run_or_404


def _bound_logs(
    logs_excerpt: Optional[str], logs_truncated: bool, max_log_bytes: int
) -> tuple[Optional[str], bool]:
    if logs_excerpt is None:
        return None, logs_truncated
    encoded = logs_excerpt.encode("utf-8")
    if len(encoded) <= max_log_bytes:
        return logs_excerpt, logs_truncated
    truncated_text = encoded[:max_log_bytes].decode("utf-8", errors="ignore")
    return truncated_text, True


def _validate_runner_ownership(run: VerificationRun, runner_id: str) -> None:
    if run.runner_id is None:
        raise ConflictError(
            "Run has not been claimed by any runner.",
            code="RUN_NOT_CLAIMED",
        )
    if run.runner_id != runner_id:
        raise ConflictError(
            "Run is currently assigned to a different runner.",
            code="RUNNER_OWNERSHIP_MISMATCH",
        )


def sweep_stale_leases(
    db: Session,
    *,
    now: Optional[datetime] = None,
) -> list[UUID]:
    """Transition active runs with expired runner leases safely to timed_out."""
    cutoff = now or utc_now()
    stale_runs = (
        db.execute(
            select(VerificationRun)
            .where(
                VerificationRun.job_status.in_(
                    [JobStatus.CLAIMED.value, JobStatus.RUNNING.value]
                ),
                VerificationRun.lease_expires_at.is_not(None),
                VerificationRun.lease_expires_at < cutoff,
                VerificationRun.cancel_requested.is_(False),
            )
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )
    if not stale_runs:
        return []

    swept_ids: list[UUID] = []
    for run in stale_runs:
        run.job_status = JobStatus.TIMED_OUT.value
        run.test_outcome = TestOutcome.ERROR.value
        run.error_code = "LEASE_EXPIRED"
        run.error_message = "Runner lease expired before verification results were submitted."
        run.completed_at = cutoff
        run.lease_expires_at = None
        run.updated_at = cutoff
        swept_ids.append(run.id)

    db.commit()
    return swept_ids


def claim_next_run(
    db: Session,
    payload: RunnerClaimRequest,
    lease_seconds: int,
    *,
    sweep_stale: bool = False,
) -> RunnerClaimResponse:
    """Atomically claim the oldest queued run using FOR UPDATE SKIP LOCKED."""
    if sweep_stale:
        sweep_stale_leases(db)

    stmt = (
        select(VerificationRun)
        .where(VerificationRun.job_status == JobStatus.QUEUED.value)
        .order_by(VerificationRun.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    run = db.execute(stmt).scalar_one_or_none()
    if run is None:
        db.commit()
        return RunnerClaimResponse(claimed=False, run=None)

    now = utc_now()
    lease_expires_at = now + timedelta(seconds=lease_seconds)

    run.job_status = JobStatus.CLAIMED.value
    run.runner_id = payload.runner_id
    run.claimed_at = now
    run.lease_expires_at = lease_expires_at
    run.updated_at = now
    db.commit()
    db.refresh(run)

    candidate_patch = db.execute(
        select(CandidatePatch).where(CandidatePatch.candidate_run_id == run.id)
    ).scalar_one_or_none()
    verified_patch_diff: Optional[str] = None
    if candidate_patch is not None:
        from app.services.patch_service import compute_diff_digest

        if (
            candidate_patch.status == "verifying"
            and candidate_patch.baseline_commit_sha == run.commit_sha
            and compute_diff_digest(candidate_patch.unified_diff) == candidate_patch.diff_digest
        ):
            verified_patch_diff = candidate_patch.unified_diff
    else:
        gen_test = db.execute(
            select(GeneratedTest).where(GeneratedTest.candidate_run_id == run.id)
        ).scalar_one_or_none()
        if gen_test is not None:
            from app.services.test_intelligence_service import compute_content_digest

            if (
                gen_test.status == "verifying"
                and gen_test.baseline_commit_sha == run.commit_sha
                and compute_content_digest(gen_test.test_code) == gen_test.content_digest
            ):
                verified_patch_diff = gen_test.unified_diff

    return RunnerClaimResponse(
        claimed=True,
        run=ClaimedRunPayload(
            run_id=run.id,
            repo_url=run.repo_url,
            commit_sha=run.commit_sha,
            branch=run.branch,
            checks_requested=list(run.checks_requested),
            timeout_seconds=run.timeout_seconds,
            claimed_at=run.claimed_at or now,
            lease_expires_at=run.lease_expires_at or lease_expires_at,
            candidate_patch_diff=verified_patch_diff,
        ),
    )


def record_heartbeat(
    db: Session,
    run_id: UUID,
    payload: RunnerHeartbeatRequest,
    lease_seconds: int,
) -> RunnerHeartbeatResponse:
    """Validate runner lease/ownership and extend heartbeat lease."""
    run = get_run_or_404(db, run_id, for_update=True)
    _validate_runner_ownership(run, payload.runner_id)

    if run.job_status == JobStatus.CANCELLED.value or run.cancel_requested:
        return RunnerHeartbeatResponse(
            run_id=run.id,
            commit_sha=run.commit_sha,
            job_status=JobStatus.CANCELLED,
            cancel_requested=True,
            lease_expires_at=None,
        )

    if run.job_status in {
        JobStatus.COMPLETED.value,
        JobStatus.FAILED.value,
        JobStatus.TIMED_OUT.value,
    }:
        raise ConflictError(
            f"Run is already in terminal job_status {run.job_status!r}.",
            code="INVALID_STATE_TRANSITION",
        )

    now = utc_now()
    if run.lease_expires_at is None or run.lease_expires_at < now:
        raise ConflictError(
            "Runner lease has expired for this run.",
            code="LEASE_EXPIRED",
        )

    if (
        run.job_status == JobStatus.RUNNING.value
        and payload.job_status == JobStatus.CLAIMED
    ):
        raise ConflictError(
            "Cannot transition run backwards from 'running' to 'claimed'.",
            code="INVALID_STATE_TRANSITION",
        )

    new_lease_expiry = now + timedelta(seconds=lease_seconds)
    run.job_status = payload.job_status.value
    if payload.job_status == JobStatus.RUNNING and run.started_at is None:
        run.started_at = now
    run.last_heartbeat_at = now
    run.lease_expires_at = new_lease_expiry
    run.updated_at = now
    db.commit()
    db.refresh(run)

    return RunnerHeartbeatResponse(
        run_id=run.id,
        commit_sha=run.commit_sha,
        job_status=JobStatus(run.job_status),
        cancel_requested=False,
        lease_expires_at=run.lease_expires_at,
    )


def submit_results(
    db: Session,
    run_id: UUID,
    payload: RunnerResultSubmissionRequest,
    max_log_bytes: int,
) -> tuple[RunnerResultSubmissionResponse, bool]:
    """Record runner results idempotently and update run lifecycle state."""
    run = get_run_or_404(db, run_id, for_update=True)

    if payload.commit_sha != run.commit_sha:
        raise ConflictError(
            "Submitted commit_sha does not match the pinned run commit_sha.",
            code="COMMIT_SHA_MISMATCH",
        )

    _validate_runner_ownership(run, payload.runner_id)

    digest_payload = payload.model_dump(
        mode="json", exclude={"idempotency_key"}
    )
    submission_digest = compute_payload_digest(digest_payload)

    existing_result = db.execute(
        select(RunResult).where(RunResult.run_id == run.id)
    ).scalar_one_or_none()

    if existing_result is not None:
        key_matches = (
            payload.idempotency_key is None
            or existing_result.submission_idempotency_key is None
            or existing_result.submission_idempotency_key == payload.idempotency_key
        )
        if existing_result.submission_digest == submission_digest and key_matches:
            return (
                RunnerResultSubmissionResponse(
                    run_id=run.id,
                    commit_sha=run.commit_sha,
                    job_status=JobStatus(existing_result.job_status),
                    test_outcome=TestOutcome(existing_result.test_outcome),
                    accepted=True,
                    duplicate=True,
                    received_at=existing_result.received_at,
                ),
                True,
            )
        raise ConflictError(
            "Results have already been submitted for this run with a different payload.",
            code="RESULT_CONFLICT",
        )

    if run.job_status == JobStatus.CANCELLED.value or run.cancel_requested:
        raise ConflictError(
            "Cannot accept result submission for a cancelled run.",
            code="RUN_CANCELLED",
        )

    if run.job_status not in {JobStatus.CLAIMED.value, JobStatus.RUNNING.value}:
        raise ConflictError(
            f"Cannot submit results when job_status is {run.job_status!r}.",
            code="INVALID_STATE_TRANSITION",
        )

    now = utc_now()
    bounded_logs, logs_truncated = _bound_logs(
        payload.logs_excerpt, payload.logs_truncated, max_log_bytes
    )

    serialized_checks = [
        check.model_dump(mode="json") for check in payload.checks
    ]
    serialized_findings = []
    for finding in payload.findings:
        item = finding.model_dump(mode="json")
        if item.get("finding_id") is None:
            item["finding_id"] = str(uuid4())
        serialized_findings.append(item)

    result_row = RunResult(
        run_id=run.id,
        runner_id=payload.runner_id,
        commit_sha=payload.commit_sha,
        job_status=payload.job_status.value,
        test_outcome=payload.test_outcome.value,
        summary=payload.summary,
        checks=serialized_checks,
        findings=serialized_findings,
        logs_excerpt=bounded_logs,
        logs_truncated=logs_truncated,
        metrics=(
            payload.metrics.model_dump(mode="json")
            if payload.metrics is not None
            else None
        ),
        submission_idempotency_key=payload.idempotency_key,
        submission_digest=submission_digest,
        started_at=payload.started_at or run.started_at,
        completed_at=payload.completed_at,
        received_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(result_row)

    run.job_status = payload.job_status.value
    run.test_outcome = payload.test_outcome.value
    run.error_code = payload.error_code
    run.error_message = payload.error_message
    if run.started_at is None:
        run.started_at = payload.started_at
    run.completed_at = payload.completed_at
    run.lease_expires_at = None
    run.updated_at = now

    findings_service.persist_runner_findings(
        db,
        run_id=run.id,
        findings=serialized_findings,
        now=now,
    )
    from app.services.test_intelligence_service import record_test_observations_for_run

    record_test_observations_for_run(
        db,
        run=run,
        checks=serialized_checks,
        findings=serialized_findings,
    )

    db.commit()
    db.refresh(result_row)

    return (
        RunnerResultSubmissionResponse(
            run_id=run.id,
            commit_sha=run.commit_sha,
            job_status=JobStatus(result_row.job_status),
            test_outcome=TestOutcome(result_row.test_outcome),
            accepted=True,
            duplicate=False,
            received_at=result_row.received_at,
        ),
        False,
    )


def issue_runner_source_auth(
    db: Session,
    *,
    run_id: UUID,
    runner_id: str,
    settings: Settings,
) -> RunnerSourceAuthResponse:
    """Issue short-lived Git clone credentials strictly to the runner owning an active run."""
    run = get_run_or_404(db, run_id)
    _validate_runner_ownership(run, runner_id)
    if run.job_status not in {JobStatus.CLAIMED.value, JobStatus.RUNNING.value}:
        raise ConflictError(
            f"Run {run_id} is in status '{run.job_status}' and cannot retrieve source credentials.",
            code="INVALID_STATE_TRANSITION",
        )

    if run.owner_user_id is None:
        return RunnerSourceAuthResponse(authenticated=False)

    gh_parts = github_service.parse_github_repo_full_name(run.repo_url, settings=settings)
    if gh_parts is None:
        return RunnerSourceAuthResponse(authenticated=False)

    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == run.owner_user_id)
    ).scalar_one_or_none()
    if conn is None:
        return RunnerSourceAuthResponse(authenticated=False)

    token = decrypt_provider_token(
        token_blob=conn.encrypted_access_token,
        secret=settings.get_github_token_encryption_secret(),
    )
    github_service.verify_repository_access(
        token=token,
        owner=gh_parts[0],
        repo=gh_parts[1],
        settings=settings,
    )
    return RunnerSourceAuthResponse(
        authenticated=True,
        provider="github",
        username="x-access-token",
        access_token=token,
    )
