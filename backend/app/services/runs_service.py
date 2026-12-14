"""Service logic for run creation, status, results, and cancellation."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

from codesentinel_contracts import (
    Finding,
    JobStatus,
    RunCancelResponse,
    RunCreateRequest,
    RunCreateResponse,
    RunMetrics,
    RunResultsResponse,
    RunStatusResponse,
    TestCheck,
    TestOutcome,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.db.models import RunResult, VerificationRun, utc_now


def compute_payload_digest(data: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hex digest of a JSON-serializable dict."""
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_run_or_404(
    db: Session, run_id: UUID, *, for_update: bool = False
) -> VerificationRun:
    """Fetch a VerificationRun by ID or raise NotFoundError."""
    stmt = select(VerificationRun).where(VerificationRun.id == run_id)
    if for_update:
        stmt = stmt.with_for_update()
    run = db.execute(stmt).scalar_one_or_none()
    if run is None:
        raise NotFoundError(f"Verification run {run_id} was not found.")
    return run


def _to_create_response(run: VerificationRun) -> RunCreateResponse:
    return RunCreateResponse(
        run_id=run.id,
        commit_sha=run.commit_sha,
        job_status=JobStatus(run.job_status),
        test_outcome=TestOutcome(run.test_outcome),
        created_at=run.created_at,
    )


def create_run(
    db: Session, payload: RunCreateRequest
) -> tuple[RunCreateResponse, bool]:
    """Create a persistent verification run or replay an idempotent creation."""
    fingerprint_data = payload.model_dump(
        mode="json", exclude={"idempotency_key"}
    )
    fingerprint = compute_payload_digest(fingerprint_data)

    if payload.idempotency_key is not None:
        existing = db.execute(
            select(VerificationRun).where(
                VerificationRun.idempotency_key == payload.idempotency_key
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.request_fingerprint != fingerprint:
                raise ConflictError(
                    "Idempotency key has already been used with a different run payload.",
                    code="IDEMPOTENCY_CONFLICT",
                )
            return _to_create_response(existing), True

    now = utc_now()
    run = VerificationRun(
        workspace_id=payload.workspace_id,
        repo_url=payload.repo_url,
        commit_sha=payload.commit_sha,
        branch=payload.branch,
        checks_requested=list(payload.checks_requested),
        timeout_seconds=payload.timeout_seconds,
        idempotency_key=payload.idempotency_key,
        request_fingerprint=fingerprint,
        job_status=JobStatus.QUEUED.value,
        test_outcome=TestOutcome.NOT_RUN.value,
        created_at=now,
        updated_at=now,
    )
    db.add(run)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if payload.idempotency_key is not None:
            existing = db.execute(
                select(VerificationRun).where(
                    VerificationRun.idempotency_key == payload.idempotency_key
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing.request_fingerprint != fingerprint:
                    raise ConflictError(
                        "Idempotency key has already been used with a different run payload.",
                        code="IDEMPOTENCY_CONFLICT",
                    ) from exc
                return _to_create_response(existing), True
        raise exc

    db.refresh(run)
    return _to_create_response(run), False


def get_run_status(db: Session, run_id: UUID) -> RunStatusResponse:
    """Return status metadata for an existing verification run."""
    run = get_run_or_404(db, run_id)
    return RunStatusResponse(
        run_id=run.id,
        repo_url=run.repo_url,
        commit_sha=run.commit_sha,
        branch=run.branch,
        job_status=JobStatus(run.job_status),
        test_outcome=TestOutcome(run.test_outcome),
        runner_id=run.runner_id,
        error_code=run.error_code,
        error_message=run.error_message,
        created_at=run.created_at,
        claimed_at=run.claimed_at,
        started_at=run.started_at,
        last_heartbeat_at=run.last_heartbeat_at,
        completed_at=run.completed_at,
        updated_at=run.updated_at,
    )


def get_run_results(db: Session, run_id: UUID) -> RunResultsResponse:
    """Return structured verification results for an existing run."""
    run = get_run_or_404(db, run_id)
    result = db.execute(
        select(RunResult).where(RunResult.run_id == run.id)
    ).scalar_one_or_none()

    if result is None:
        return RunResultsResponse(
            run_id=run.id,
            commit_sha=run.commit_sha,
            job_status=JobStatus(run.job_status),
            test_outcome=TestOutcome(run.test_outcome),
            checks=[],
            findings=[],
            logs_truncated=False,
            started_at=run.started_at,
            completed_at=run.completed_at,
        )

    return RunResultsResponse(
        run_id=run.id,
        commit_sha=result.commit_sha,
        job_status=JobStatus(result.job_status),
        test_outcome=TestOutcome(result.test_outcome),
        summary=result.summary,
        checks=[TestCheck.model_validate(item) for item in result.checks],
        findings=[Finding.model_validate(item) for item in result.findings],
        logs_excerpt=result.logs_excerpt,
        logs_truncated=result.logs_truncated,
        metrics=(
            RunMetrics.model_validate(result.metrics)
            if result.metrics is not None
            else None
        ),
        started_at=result.started_at,
        completed_at=result.completed_at,
    )


def cancel_run(db: Session, run_id: UUID) -> RunCancelResponse:
    """Cancel a queued, claimed, or running verification run."""
    run = get_run_or_404(db, run_id, for_update=True)

    if run.job_status == JobStatus.CANCELLED.value:
        return RunCancelResponse(
            run_id=run.id,
            commit_sha=run.commit_sha,
            job_status=JobStatus.CANCELLED,
            test_outcome=TestOutcome(run.test_outcome),
            cancelled_at=run.cancelled_at or run.updated_at,
        )

    non_cancellable = {
        JobStatus.COMPLETED.value,
        JobStatus.FAILED.value,
        JobStatus.TIMED_OUT.value,
    }
    if run.job_status in non_cancellable:
        raise ConflictError(
            f"Cannot cancel run in terminal job_status {run.job_status!r}.",
            code="INVALID_STATE_TRANSITION",
        )

    now = utc_now()
    run.job_status = JobStatus.CANCELLED.value
    run.cancel_requested = True
    run.cancelled_at = now
    run.lease_expires_at = None
    run.updated_at = now
    db.commit()
    db.refresh(run)

    return RunCancelResponse(
        run_id=run.id,
        commit_sha=run.commit_sha,
        job_status=JobStatus.CANCELLED,
        test_outcome=TestOutcome(run.test_outcome),
        cancelled_at=run.cancelled_at or now,
    )
