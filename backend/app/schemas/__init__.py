"""Backend schemas for Phase 14 endpoints built on codesentinel_contracts."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from codesentinel_ai import VerifiedFact
from codesentinel_contracts import (
    FindingSeverity,
    RunStatusResponse,
)
from codesentinel_contracts.validators import (
    CategoryStr,
    MessageStr,
    PositiveColumnInt,
    PositiveLineInt,
    RelativeFilePath,
    RuleId,
    SnippetStr,
    StrictContractModel,
    SuggestionStr,
    TitleStr,
)
from pydantic import Field


class FindingStatus(str, Enum):
    """Triage lifecycle state for a persisted finding."""

    OPEN = "open"
    ACCEPTED = "accepted"
    DISMISSED = "dismissed"
    FIXED = "fixed"


class RunListResponse(StrictContractModel):
    """Paginated list of verification runs matching filter criteria."""

    items: list[RunStatusResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    has_more: bool


class PersistedFindingResponse(StrictContractModel):
    """Persisted finding record separating provenance and triage state."""

    id: UUID
    finding_id: UUID
    run_id: UUID
    rule_id: RuleId
    severity: FindingSeverity
    title: TitleStr
    message: MessageStr
    file_path: RelativeFilePath
    line: Optional[PositiveLineInt] = None
    column: Optional[PositiveColumnInt] = None
    snippet: Optional[SnippetStr] = None
    suggestion: Optional[SuggestionStr] = None
    category: Optional[CategoryStr] = None
    status: FindingStatus
    source: str
    is_ai_generated: bool
    verified_fact: bool
    resolution_note: Optional[str] = Field(default=None, max_length=1000)
    resolved_by_user_id: Optional[UUID] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class RunFindingsListResponse(StrictContractModel):
    """Persisted findings attached to a verification run."""

    run_id: UUID
    items: list[PersistedFindingResponse]
    total: int = Field(ge=0)


class FindingUpdateRequest(StrictContractModel):
    """Payload for accepting, dismissing, or reopening a persisted finding."""

    status: FindingStatus
    resolution_note: Optional[str] = Field(default=None, max_length=1000)


class RunAiAnalysisResponse(StrictContractModel):
    """Structured post-run AI analysis stored separately from verified facts."""

    run_id: UUID
    analysis_status: str
    provider: str
    model: Optional[str] = None
    summary: str
    verified_facts: list[VerifiedFact]
    ai_findings: list[PersistedFindingResponse]
    rejected_ungrounded_count: int = Field(ge=0)
    diagnostic_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AuthenticatedUserResponse(StrictContractModel):
    """Current authenticated user session profile."""

    user_id: UUID
    email: str
    display_name: str
    auth_provider: Optional[str] = None
    workspace_id: Optional[UUID] = None
    expires_at: Optional[datetime] = None


class AuthProvidersStatusResponse(StrictContractModel):
    """Honest server configuration status for user authentication providers."""

    auth_required: bool
    providers: dict[str, bool]
    session_authenticated: bool
