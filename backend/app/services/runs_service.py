"""Service logic for run creation, status, results, and cancellation."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional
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
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedPrincipal, enforce_run_ownership
from app.core.config import Settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from app.db.models import GitHubConnection, RunResult, User, VerificationRun, Workspace, utc_now
from app.schemas import RunListResponse
from app.services import github_service


def ensure_user_for_principal(
    db: Session, principal: AuthenticatedPrincipal
) -> User:
    """Ensure a User row exists for a verified JWT principal (for FK integrity)."""
    user = db.execute(select(User).where(User.id == principal.user_id)).scalar_one_or_none()
    if user is not None:
        return user
    existing_by_email = db.execute(
        select(User).where(User.email == principal.email.lower())
    ).scalar_one_or_none()
    if existing_by_email is not None:
        if existing_by_email.id != principal.user_id:
            raise ConflictError(
                "Account email is already bound to a different user identity.",
                code="ACCOUNT_CONFLICT",
            )
        return existing_by_email
    now = utc_now()
    user = User(
        id=principal.user_id,
        email=principal.email.lower(),
        display_name=principal.display_name or principal.email,
        auth_provider=principal.auth_provider,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()
    return user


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


def _to_status_response(run: VerificationRun) -> RunStatusResponse:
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


def _authorize_workspace(
    db: Session,
    *,
    workspace_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    action: str,
) -> Workspace:
    """Verify workspace existence and ownership against PostgreSQL."""
    if principal is None:
        raise UnauthorizedError(
            f"Authentication is required to {action} runs in a workspace."
        )

    workspace = db.execute(
        select(Workspace).where(Workspace.id == workspace_id)
    ).scalar_one_or_none()
    if workspace is None:
        raise NotFoundError(f"Workspace {workspace_id} was not found.")

    if workspace.owner_user_id is None or workspace.owner_user_id != principal.user_id:
        raise ForbiddenError(
            "You do not have permission to access this workspace."
        )

    if principal.workspace_id is not None and workspace.id != principal.workspace_id:
        raise ForbiddenError(
            "You do not have permission to access runs in this workspace."
        )

    return workspace


def create_run(
    db: Session,
    payload: RunCreateRequest,
    *,
    owner: Optional[AuthenticatedPrincipal] = None,
    settings: Optional[Settings] = None,
) -> tuple[RunCreateResponse, bool]:
    """Create a persistent verification run or replay an idempotent creation."""
    effective_workspace_id: Optional[UUID] = None
    if payload.workspace_id is not None:
        workspace = _authorize_workspace(
            db,
            workspace_id=payload.workspace_id,
            principal=owner,
            action="create",
        )
        effective_workspace_id = workspace.id
    elif owner is not None and owner.workspace_id is not None:
        workspace = _authorize_workspace(
            db,
            workspace_id=owner.workspace_id,
            principal=owner,
            action="create",
        )
        effective_workspace_id = workspace.id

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
            if existing.owner_user_id is not None:
                if owner is None:
                    raise UnauthorizedError(
                        "Authentication is required to replay this run request."
                    )
                if existing.owner_user_id != owner.user_id:
                    raise ConflictError(
                        "Idempotency key has already been used with a different run payload.",
                        code="IDEMPOTENCY_CONFLICT",
                    )
            if existing.request_fingerprint != fingerprint:
                raise ConflictError(
                    "Idempotency key has already been used with a different run payload.",
                    code="IDEMPOTENCY_CONFLICT",
                )
            return _to_create_response(existing), True

    now = utc_now()
    persisted_owner_id = (
        ensure_user_for_principal(db, owner).id if owner is not None else None
    )
    if persisted_owner_id is not None and settings is not None:
        gh_parts = github_service.parse_github_repo_full_name(
            payload.repo_url, settings=settings
        )
        if gh_parts is not None:
            gh_conn = db.execute(
                select(GitHubConnection).where(
                    GitHubConnection.user_id == persisted_owner_id
                )
            ).scalar_one_or_none()
            if gh_conn is not None:
                gh_token = github_service.get_decrypted_github_token(
                    db, user_id=persisted_owner_id, settings=settings
                )
                github_service.verify_repository_access(
                    token=gh_token,
                    owner=gh_parts[0],
                    repo=gh_parts[1],
                    settings=settings,
                )

    run = VerificationRun(
        workspace_id=effective_workspace_id,
        owner_user_id=persisted_owner_id,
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
                if existing.owner_user_id is not None and (
                    owner is None or existing.owner_user_id != owner.user_id
                ):
                    raise ConflictError(
                        "Idempotency key has already been used with a different run payload.",
                        code="IDEMPOTENCY_CONFLICT",
                    ) from exc
                if existing.request_fingerprint != fingerprint:
                    raise ConflictError(
                        "Idempotency key has already been used with a different run payload.",
                        code="IDEMPOTENCY_CONFLICT",
                    ) from exc
                return _to_create_response(existing), True
        raise exc

    db.refresh(run)
    return _to_create_response(run), False


def list_runs(
    db: Session,
    *,
    limit: int = 20,
    offset: int = 0,
    job_status: Optional[JobStatus] = None,
    test_outcome: Optional[TestOutcome] = None,
    repo_url: Optional[str] = None,
    commit_sha: Optional[str] = None,
    workspace_id: Optional[UUID] = None,
    principal: Optional[AuthenticatedPrincipal] = None,
    auth_required: bool = False,
) -> RunListResponse:
    """List verification runs with pagination, filters, and strict ownership scoping."""
    filters = []
    if principal is not None:
        filters.append(VerificationRun.owner_user_id == principal.user_id)
        if principal.workspace_id is not None:
            filters.append(VerificationRun.workspace_id == principal.workspace_id)
    elif not auth_required:
        # Anonymous listing in demo/dev mode only exposes unowned, workspace-less runs.
        filters.append(VerificationRun.owner_user_id.is_(None))
        filters.append(VerificationRun.workspace_id.is_(None))
    else:
        raise UnauthorizedError("Authentication is required to list verification runs.")

    if job_status is not None:
        filters.append(VerificationRun.job_status == job_status.value)
    if test_outcome is not None:
        filters.append(VerificationRun.test_outcome == test_outcome.value)
    if repo_url:
        filters.append(VerificationRun.repo_url == repo_url.strip())
    if commit_sha:
        filters.append(VerificationRun.commit_sha == commit_sha.strip().lower())
    if workspace_id is not None:
        authorized_workspace = _authorize_workspace(
            db,
            workspace_id=workspace_id,
            principal=principal,
            action="list",
        )
        filters.append(VerificationRun.workspace_id == authorized_workspace.id)

    total_stmt = select(func.count()).select_from(VerificationRun).where(*filters)
    total = int(db.execute(total_stmt).scalar_one())

    rows_stmt = (
        select(VerificationRun)
        .where(*filters)
        .order_by(VerificationRun.created_at.desc(), VerificationRun.id.desc())
        .limit(limit)
        .offset(offset)
    )
    runs = db.execute(rows_stmt).scalars().all()
    items = [_to_status_response(run) for run in runs]
    return RunListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + len(items)) < total,
    )


def get_run_status(
    db: Session,
    run_id: UUID,
    *,
    principal: Optional[AuthenticatedPrincipal] = None,
    auth_required: bool = False,
) -> RunStatusResponse:
    """Return status metadata for an existing verification run."""
    run = get_run_or_404(db, run_id)
    enforce_run_ownership(run, principal, auth_required=auth_required)
    return _to_status_response(run)


def build_run_results_response(
    db: Session,
    run: VerificationRun,
) -> RunResultsResponse:
    """Serialize RunResult rows for an already-authorized VerificationRun."""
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


def get_run_results(
    db: Session,
    run_id: UUID,
    *,
    principal: Optional[AuthenticatedPrincipal] = None,
    auth_required: bool = False,
) -> RunResultsResponse:
    """Return structured verification results for an existing run."""
    run = get_run_or_404(db, run_id)
    enforce_run_ownership(run, principal, auth_required=auth_required)
    return build_run_results_response(db, run)


def cancel_run(
    db: Session,
    run_id: UUID,
    *,
    principal: Optional[AuthenticatedPrincipal] = None,
    auth_required: bool = False,
) -> RunCancelResponse:
    """Cancel a queued, claimed, or running verification run."""
    run = get_run_or_404(db, run_id, for_update=True)
    enforce_run_ownership(run, principal, auth_required=auth_required)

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
