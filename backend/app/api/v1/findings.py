"""Finding triage endpoints (/api/v1/findings)."""

from __future__ import annotations

from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthenticatedPrincipal,
    enforce_rate_limit,
    get_app_settings,
    get_optional_principal,
)
from app.core.config import Settings
from app.db.session import get_db
from app.schemas import FindingUpdateRequest, PersistedFindingResponse
from app.services import findings_service

router = APIRouter(
    prefix="/api/v1/findings",
    tags=["findings"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.patch("/{finding_id}", response_model=PersistedFindingResponse)
def update_finding_endpoint(
    finding_id: UUID,
    payload: FindingUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_optional_principal)
    ],
) -> PersistedFindingResponse:
    """Accept, dismiss, mark fixed, or reopen a persisted finding."""
    return findings_service.update_finding_status(
        db,
        finding_id=finding_id,
        payload=payload,
        principal=principal,
        auth_required=settings.effective_auth_required,
    )
