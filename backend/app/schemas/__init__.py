"""Backend schemas for Phase 14 endpoints built on codesentinel_contracts."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal, Optional
from uuid import UUID

from codesentinel_ai import VerifiedFact
from codesentinel_contracts import (
    FindingSeverity,
    RunStatusResponse,
)
from codesentinel_contracts.limits import DEFAULT_TIMEOUT_SECONDS, MAX_CHECKS_REQUESTED
from codesentinel_contracts.validators import (
    CategoryStr,
    CheckName,
    CommitSha,
    IdempotencyKey,
    MessageStr,
    PositiveColumnInt,
    PositiveLineInt,
    RelativeFilePath,
    RuleId,
    RunnerId,
    SafeRefName,
    SnippetStr,
    StrictContractModel,
    SuggestionStr,
    TimeoutSecondsInt,
    TitleStr,
)
from pydantic import BaseModel, ConfigDict, Field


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


class GitHubAuthorizeResponse(StrictContractModel):
    """OAuth authorization URL returned to link or authorize GitHub access."""

    authorize_url: str


class GitHubConnectionStatusResponse(StrictContractModel):
    """Sanitized status for the authenticated user's GitHub authorization."""

    oauth_configured: bool
    connected: bool
    github_login: Optional[str] = None
    github_user_id: Optional[str] = None
    scopes: list[str] = Field(default_factory=list)
    updated_at: Optional[datetime] = None


class GitHubRepoPermissions(StrictContractModel):
    """Effective permissions reported by GitHub for the authorized user."""

    pull: bool = False
    push: bool = False
    admin: bool = False
    maintain: bool = False
    triage: bool = False


class GitHubRepositorySummary(StrictContractModel):
    """Authorized GitHub repository summary without sensitive credentials."""

    id: int
    owner: str
    name: str
    full_name: str
    private: bool
    default_branch: str
    html_url: str
    clone_url: str
    description: Optional[str] = None
    updated_at: Optional[datetime] = None
    permissions: GitHubRepoPermissions


class GitHubRepositoryListResponse(StrictContractModel):
    """Paginated list of GitHub repositories accessible to the authorized user."""

    items: list[GitHubRepositorySummary]
    page: int = Field(ge=1)
    per_page: int = Field(ge=1, le=100)
    has_more: bool


class GitHubBranchSummary(StrictContractModel):
    """Branch metadata with head commit SHA for an authorized repository."""

    name: str
    commit_sha: CommitSha
    protected: bool = False


class GitHubBranchListResponse(StrictContractModel):
    """Authorized branch list for a selected GitHub repository."""

    repository: str
    default_branch: str
    items: list[GitHubBranchSummary]


class GitHubSourceEntry(StrictContractModel):
    """Directory entry returned when browsing authorized repository source."""

    name: str
    path: str
    type: Literal["file", "dir", "symlink", "submodule"]
    size: int = Field(ge=0)
    sha: str


class GitHubSourceRetrievalResponse(BaseModel):
    """Authorized repository source tree or bounded file contents."""

    model_config = ConfigDict(extra="forbid")

    repository: str
    ref: str
    path: str
    kind: Literal["tree", "file"]
    sha: Optional[str] = None
    size: Optional[int] = Field(default=None, ge=0)
    encoding: Optional[str] = None
    content: Optional[str] = None
    truncated: bool = False
    entries: list[GitHubSourceEntry] = Field(default_factory=list)


class GitHubRunCreateRequest(StrictContractModel):
    """Submit a verification run against an authorized GitHub repository."""

    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)
    commit_sha: Optional[CommitSha] = None
    branch: Optional[SafeRefName] = None
    checks_requested: list[CheckName] = Field(
        default_factory=list, max_length=MAX_CHECKS_REQUESTED
    )
    timeout_seconds: TimeoutSecondsInt = DEFAULT_TIMEOUT_SECONDS
    workspace_id: Optional[UUID] = None
    idempotency_key: Optional[IdempotencyKey] = None


class RunnerSourceAuthRequest(StrictContractModel):
    """Runner request for short-lived Git source clone credentials."""

    runner_id: RunnerId


class RunnerSourceAuthResponse(StrictContractModel):
    """Ephemeral source retrieval credentials issued strictly to the assigned runner."""

    authenticated: bool
    provider: Optional[str] = None
    username: Optional[str] = None
    access_token: Optional[str] = None
