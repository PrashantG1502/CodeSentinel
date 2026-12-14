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
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, require_runner_auth
from app.core.config import Settings
from app.db.session import get_db
from app.services import runner_service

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
        db, payload, lease_seconds=settings.runner_lease_seconds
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
    "/runs/{run_id}/results",
    response_model=RunnerResultSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_results_endpoint(
    run_id: UUID,
    payload: RunnerResultSubmissionRequest,
    response: Response,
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
    return result
