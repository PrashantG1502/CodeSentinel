"""Candidate patch lifecycle and baseline-vs-candidate comparison endpoints."""

from __future__ import annotations

from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, status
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
    CandidatePatchCreateRequest,
    CandidatePatchDecisionRequest,
    CandidatePatchListResponse,
    CandidatePatchResponse,
    PatchComparisonResponse,
)
from app.services import patch_service

router = APIRouter(
    prefix="/api/v1",
    tags=["patches"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.get("/runs/{run_id}/patches", response_model=CandidatePatchListResponse)
def list_run_patches_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> CandidatePatchListResponse:
    """List candidate patches proposed for a baseline verification run."""
    return patch_service.list_patches_for_run(
        db,
        run_id=run_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.post(
    "/runs/{run_id}/patches",
    response_model=CandidatePatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_run_patch_endpoint(
    run_id: UUID,
    payload: CandidatePatchCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> CandidatePatchResponse:
    """Create a candidate patch proposal linked to a baseline run."""
    return patch_service.create_candidate_patch(
        db,
        run_id=run_id,
        payload=payload,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.post("/patches/{patch_id}/decision", response_model=CandidatePatchResponse)
def decide_patch_endpoint(
    patch_id: UUID,
    payload: CandidatePatchDecisionRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> CandidatePatchResponse:
    """Record human approval or rejection for a candidate patch."""
    return patch_service.decide_candidate_patch(
        db,
        patch_id=patch_id,
        payload=payload,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.post("/patches/{patch_id}/verify", response_model=CandidatePatchResponse)
def verify_patch_endpoint(
    patch_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> CandidatePatchResponse:
    """Queue isolated candidate verification for an approved patch."""
    return patch_service.verify_candidate_patch(
        db,
        patch_id=patch_id,
        principal=principal,
        settings=settings,
    )


@router.get("/patches/{patch_id}/comparison", response_model=PatchComparisonResponse)
def get_patch_comparison_endpoint(
    patch_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> PatchComparisonResponse:
    """Compare baseline and candidate verification outcomes and findings."""
    return patch_service.get_patch_comparison(
        db,
        patch_id=patch_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )
