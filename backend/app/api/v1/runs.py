"""Public verification run endpoints (/api/v1/runs)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from codesentinel_contracts import (
    RunCancelResponse,
    RunCreateRequest,
    RunCreateResponse,
    RunResultsResponse,
    RunStatusResponse,
)
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import runs_service

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


@router.post(
    "",
    response_model=RunCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_run_endpoint(
    payload: RunCreateRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> RunCreateResponse:
    """Validate and persist a new verification run."""
    result, replayed = runs_service.create_run(db, payload)
    if replayed:
        response.status_code = status.HTTP_200_OK
    return result


@router.get("/{run_id}", response_model=RunStatusResponse)
def get_run_status_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> RunStatusResponse:
    """Retrieve lifecycle status and metadata for a verification run."""
    return runs_service.get_run_status(db, run_id)


@router.get("/{run_id}/results", response_model=RunResultsResponse)
def get_run_results_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> RunResultsResponse:
    """Retrieve structured test checks, findings, and bounded logs for a run."""
    return runs_service.get_run_results(db, run_id)


@router.post("/{run_id}/cancel", response_model=RunCancelResponse)
def cancel_run_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> RunCancelResponse:
    """Cancel an active or queued verification run."""
    return runs_service.cancel_run(db, run_id)
