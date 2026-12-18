"""Repository security scanning endpoints (/api/v1/security)."""

from __future__ import annotations

from typing import Annotated, Optional
from uuid import UUID

from codesentinel_contracts import RunCreateResponse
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
    SecurityScanCreateRequest,
    SecurityScanDetailResponse,
    SecurityScanListResponse,
)
from app.services import security_scan_service

router = APIRouter(
    prefix="/api/v1/security",
    tags=["security"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.post(
    "/scans",
    response_model=RunCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_security_scan_endpoint(
    payload: SecurityScanCreateRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> RunCreateResponse:
    """Queue a repository security scan for an authorized GitHub repository."""
    result, replayed = security_scan_service.create_security_scan(
        db,
        payload,
        principal=principal,
        settings=settings,
    )
    if replayed:
        response.status_code = status.HTTP_200_OK
    return result


@router.get("/scans", response_model=SecurityScanListResponse)
def list_security_scans_endpoint(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SecurityScanListResponse:
    """List repository security scans visible to the authenticated user."""
    return security_scan_service.list_security_scans(
        db,
        principal=principal,
        auth_required=settings.effective_auth_required,
        limit=limit,
    )


@router.get("/scans/{run_id}", response_model=SecurityScanDetailResponse)
def get_security_scan_detail_endpoint(
    run_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> SecurityScanDetailResponse:
    """Retrieve scanner coverage, findings, and posture for a security scan."""
    return security_scan_service.get_security_scan_detail(
        db,
        run_id=run_id,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )
