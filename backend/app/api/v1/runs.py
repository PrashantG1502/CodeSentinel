"""Public verification run endpoints (/api/v1/runs)."""

from __future__ import annotations

from typing import Annotated, Optional
from uuid import UUID

from codesentinel_contracts import (
    FindingSeverity,
    JobStatus,
    RunCancelResponse,
    RunCreateRequest,
    RunCreateResponse,
    RunResultsResponse,
    RunStatusResponse,
    TestOutcome,
)
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthenticatedPrincipal,
    enforce_rate_limit,
    get_app_settings,
    get_optional_principal,
)
from app.core.config import Settings
from app.db.session import get_db
from app.schemas import (
    FindingStatus,
    RunAiAnalysisResponse,
    RunFindingsListResponse,
    RunImpactResponse,
    RunListResponse,
)
from app.services import findings_service, impact_service, runs_service

router = APIRouter(
    prefix="/api/v1/runs",
    tags=["runs"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.get("", response_model=RunListResponse)
def list_runs_endpoint(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    job_status: Optional[JobStatus] = None,
    test_outcome: Optional[TestOutcome] = None,
    repo_url: Optional[str] = Query(default=None, max_length=512),
    commit_sha: Optional[str] = Query(default=None, min_length=40, max_length=40),
    workspace_id: Optional[UUID] = None,
) -> RunListResponse:
    """List verification runs with pagination, status/outcome filters, and ownership scope."""
    return runs_service.list_runs(
        db,
        limit=limit,
        offset=offset,
        job_status=job_status,
        test_outcome=test_outcome,
        repo_url=repo_url,
        commit_sha=commit_sha,
        workspace_id=workspace_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.post(
    "",
    response_model=RunCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_run_endpoint(
    payload: RunCreateRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> RunCreateResponse:
    """Validate and persist a new verification run."""
    result, replayed = runs_service.create_run(
        db,
        payload,
        owner=principal,
        settings=settings,
    )
    if replayed:
        response.status_code = status.HTTP_200_OK
    return result


@router.get("/{run_id}", response_model=RunStatusResponse)
def get_run_status_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> RunStatusResponse:
    """Retrieve lifecycle status and metadata for a verification run."""
    return runs_service.get_run_status(
        db,
        run_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.get("/{run_id}/results", response_model=RunResultsResponse)
def get_run_results_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> RunResultsResponse:
    """Retrieve structured test checks, runner findings, and bounded logs for a run."""
    return runs_service.get_run_results(
        db,
        run_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.get("/{run_id}/findings", response_model=RunFindingsListResponse)
def list_run_findings_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
    finding_status: Annotated[Optional[FindingStatus], Query(alias="status")] = None,
    severity: Optional[FindingSeverity] = None,
    include_ai: bool = True,
) -> RunFindingsListResponse:
    """Retrieve persistent findings and triage state for a verification run."""
    return findings_service.list_findings_for_run(
        db,
        run_id=run_id,
        status_filter=finding_status,
        severity_filter=severity,
        include_ai=include_ai,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.get("/{run_id}/ai-analysis", response_model=RunAiAnalysisResponse)
def get_run_ai_analysis_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> RunAiAnalysisResponse:
    """Retrieve grounded AI analysis separately from verified execution results."""
    return findings_service.get_ai_analysis_for_run(
        db,
        run_id=run_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.get("/{run_id}/impact", response_model=RunImpactResponse)
def get_run_impact_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> RunImpactResponse:
    """Retrieve repository-derived file impact graph and explainable risk score."""
    return impact_service.get_run_impact(
        db,
        run_id=run_id,
        principal=principal,
        settings=settings,
    )


@router.post("/{run_id}/cancel", response_model=RunCancelResponse)
def cancel_run_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> RunCancelResponse:
    """Cancel an active or queued verification run."""
    return runs_service.cancel_run(
        db,
        run_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )
