"""AI auto test generation and flaky test detection endpoints."""

from __future__ import annotations

from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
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
    FlakyTestListResponse,
    GeneratedTestCreateRequest,
    GeneratedTestDecisionRequest,
    GeneratedTestListResponse,
    GeneratedTestResponse,
)
from app.services import test_intelligence_service

router = APIRouter(
    prefix="/api/v1",
    tags=["test-intelligence"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.get("/runs/{run_id}/generated-tests", response_model=GeneratedTestListResponse)
def list_generated_tests_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> GeneratedTestListResponse:
    """List AI-generated test proposals for a verification run."""
    return test_intelligence_service.list_generated_tests_for_run(
        db,
        run_id=run_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.post(
    "/runs/{run_id}/generated-tests",
    response_model=GeneratedTestResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_test_endpoint(
    run_id: UUID,
    payload: GeneratedTestCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> GeneratedTestResponse:
    """Generate a grounded test proposal using the canonical AI provider."""
    return test_intelligence_service.generate_test_for_run(
        db,
        run_id=run_id,
        payload=payload,
        principal=principal,
        settings=settings,
    )


@router.post("/generated-tests/{test_id}/decision", response_model=GeneratedTestResponse)
def decide_generated_test_endpoint(
    test_id: UUID,
    payload: GeneratedTestDecisionRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> GeneratedTestResponse:
    """Approve or reject a generated test bound to its content digest."""
    return test_intelligence_service.decide_generated_test(
        db,
        test_id=test_id,
        payload=payload,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )


@router.post("/generated-tests/{test_id}/verify", response_model=GeneratedTestResponse)
def verify_generated_test_endpoint(
    test_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> GeneratedTestResponse:
    """Execute an approved generated test inside the isolated runner sandbox."""
    return test_intelligence_service.verify_generated_test(
        db,
        test_id=test_id,
        principal=principal,
        settings=settings,
    )


@router.get("/flaky-tests", response_model=FlakyTestListResponse)
def list_flaky_tests_endpoint(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
    repo_url: Optional[str] = Query(default=None, max_length=512),
    commit_sha: Optional[str] = Query(default=None, min_length=40, max_length=40),
) -> FlakyTestListResponse:
    """Return deterministic flaky test classifications across comparable runs."""
    return test_intelligence_service.detect_flaky_tests(
        db,
        principal=principal,
        auth_required=settings.effective_auth_required,
        repo_url=repo_url,
        commit_sha=commit_sha,
    )
