"""Runner-only authenticated endpoints (/api/v1/runner)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from codesentinel_contracts import (
    RunnerClaimRequest,
    RunnerClaimResponse,
    RunnerHeartbeatRequest,
    RunnerHeartbeatResponse,
    RunnerResultSubmissionRequest,
    RunnerResultSubmissionResponse,
)
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, require_runner_auth
from app.core.config import Settings
from app.db.session import ensure_session_factory, get_db
from app.schemas import RunnerSourceAuthRequest, RunnerSourceAuthResponse
from app.services import ai_service, runner_service

router = APIRouter(
    prefix="/api/v1/runner",
    tags=["runner"],
    dependencies=[Depends(require_runner_auth)],
)


@router.post("/claim", response_model=RunnerClaimResponse)
def claim_run_endpoint(
    payload: RunnerClaimRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RunnerClaimResponse:
    """Atomically claim the next queued verification run."""
    return runner_service.claim_next_run(
        db,
        payload,
        lease_seconds=settings.runner_lease_seconds,
        sweep_stale=settings.stale_lease_sweep_enabled,
    )


@router.post(
    "/runs/{run_id}/heartbeat",
    response_model=RunnerHeartbeatResponse,
)
def heartbeat_endpoint(
    run_id: UUID,
    payload: RunnerHeartbeatRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RunnerHeartbeatResponse:
    """Update active job status, check cancellation, and extend runner lease."""
    return runner_service.record_heartbeat(
        db,
        run_id=run_id,
        payload=payload,
        lease_seconds=settings.runner_lease_seconds,
    )


@router.post(
    "/runs/{run_id}/source-auth",
    response_model=RunnerSourceAuthResponse,
)
def fetch_runner_source_auth_endpoint(
    run_id: UUID,
    payload: RunnerSourceAuthRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RunnerSourceAuthResponse:
    """Authorize and issue ephemeral GitHub clone credentials to the active assigned runner."""
    return runner_service.issue_runner_source_auth(
        db,
        run_id=run_id,
        runner_id=payload.runner_id,
        settings=settings,
    )


@router.post(
    "/runs/{run_id}/results",
    response_model=RunnerResultSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_results_endpoint(
    run_id: UUID,
    payload: RunnerResultSubmissionRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RunnerResultSubmissionResponse:
    """Submit structured verification results idempotently for a claimed run."""
    result, is_duplicate = runner_service.submit_results(
        db,
        run_id=run_id,
        payload=payload,
        max_log_bytes=settings.max_log_bytes,
    )
    if is_duplicate:
        response.status_code = status.HTTP_200_OK
    elif settings.ai_enabled:
        session_factory = ensure_session_factory(request)
        background_tasks.add_task(
            ai_service.analyze_run_in_background,
            session_factory,
            run_id,
        )
    return result
