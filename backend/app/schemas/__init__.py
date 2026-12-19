"""Backend schemas for Phase 14 endpoints built on codesentinel_contracts."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal, Optional
from uuid import UUID

from codesentinel_ai import VerifiedFact
from codesentinel_contracts import (
    FindingSeverity,
    JobStatus,
    RunStatusResponse,
    TestOutcome,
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


class ImpactDependencyEdge(StrictContractModel):
    """Explicit file-level dependency or test-association edge derived from source or naming."""

    source: str
    target: str
    relationship_type: Literal[
        "direct_import",
        "direct_test_import",
        "inferred_test_naming",
    ]
    confidence: Literal["high", "medium", "low"]
    evidence: str
    line: Optional[int] = Field(default=None, ge=1)


class RiskFactor(StrictContractModel):
    """Deterministic component of the explainable change-risk score."""

    key: str
    label: str
    points: int = Field(ge=0)
    max_points: int = Field(ge=1)
    status: Literal["observed", "missing"]
    evidence: str


class RunRiskAssessment(StrictContractModel):
    """Explainable, reproducible heuristic change-risk assessment."""

    score: int = Field(ge=0, le=100)
    level: Literal["low", "medium", "high", "critical"]
    confidence: Literal["high", "medium", "low"]
    is_estimate: bool = True
    explanation: str
    factors: list[RiskFactor]
    missing_evidence: list[str] = Field(default_factory=list)


class RunImpactResponse(StrictContractModel):
    """Repository-derived file-level impact graph and explainable risk score."""

    run_id: UUID
    commit_sha: CommitSha
    analysis_scope: Literal["file_imports_and_risk"] = "file_imports_and_risk"
    analysis_status: Literal["complete", "partial", "metadata_only"]
    source_access_available: bool
    supported_languages: list[str]
    affected_files: list[str]
    parsed_files: list[str]
    unsupported_files: list[str]
    associated_tests: list[str]
    edges: list[ImpactDependencyEdge]
    risk: RunRiskAssessment
    limitations: list[str] = Field(default_factory=list)


SecurityCheckName = Literal["ruff_security", "secret_scan", "npm_audit"]


class SecurityScanCreateRequest(StrictContractModel):
    """Submit a repository security scan for an authorized GitHub repository."""

    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)
    commit_sha: Optional[CommitSha] = None
    branch: Optional[SafeRefName] = None
    checks_requested: list[SecurityCheckName] = Field(
        default_factory=lambda: ["ruff_security", "secret_scan"],
        min_length=1,
        max_length=3,
    )
    timeout_seconds: TimeoutSecondsInt = DEFAULT_TIMEOUT_SECONDS
    idempotency_key: Optional[IdempotencyKey] = None


class SecurityScannerStatus(StrictContractModel):
    """Execution status for an individual security scanner."""

    name: str
    status: Literal["passed", "failed", "error", "not_run", "unavailable"]
    duration_ms: Optional[int] = Field(default=None, ge=0)
    message: Optional[str] = None


class SecuritySeverityCounts(StrictContractModel):
    """Aggregated security finding counts by severity."""

    critical: int = Field(ge=0)
    high: int = Field(ge=0)
    medium: int = Field(ge=0)
    low: int = Field(ge=0)
    info: int = Field(ge=0)
    total_open: int = Field(ge=0)


class SecurityPostureSummary(StrictContractModel):
    """Explainable security posture summary; unverified when no scanner executed."""

    status: Literal["scored", "unverified"]
    score: Optional[int] = Field(default=None, ge=0, le=100)
    level: Optional[Literal["low", "medium", "high", "critical"]] = None
    is_estimate: bool = True
    executed_scanners: int = Field(ge=0)
    requested_scanners: int = Field(ge=0)
    explanation: str
    limitations: list[str] = Field(default_factory=list)


class SecurityScanSummary(StrictContractModel):
    """Summary row for security scan history."""

    run_id: UUID
    repo_url: str
    commit_sha: CommitSha
    branch: Optional[str] = None
    job_status: JobStatus
    test_outcome: TestOutcome
    checks_requested: list[str]
    severity_counts: SecuritySeverityCounts
    created_at: datetime
    completed_at: Optional[datetime] = None


class SecurityScanListResponse(StrictContractModel):
    """List of repository security scans."""

    items: list[SecurityScanSummary]
    total: int = Field(ge=0)


class SecurityScanDetailResponse(StrictContractModel):
    """Detailed security scan status, scanner coverage, findings, and posture."""

    run_id: UUID
    repo_url: str
    commit_sha: CommitSha
    branch: Optional[str] = None
    job_status: JobStatus
    test_outcome: TestOutcome
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    scanners: list[SecurityScannerStatus]
    findings: list[PersistedFindingResponse]
    posture: SecurityPostureSummary
    created_at: datetime
    completed_at: Optional[datetime] = None


PatchStatus = Literal[
    "proposed",
    "approved",
    "rejected",
    "verifying",
    "verified",
    "verification_failed",
    "blocked",
]
PatchComparisonVerdict = Literal["fixed", "regressed", "unchanged", "unverified"]


class CandidatePatchCreateRequest(StrictContractModel):
    """Propose a candidate unified-diff patch linked to a baseline verification run."""

    title: TitleStr
    unified_diff: str = Field(min_length=1, max_length=200_000)
    finding_id: Optional[UUID] = None


class CandidatePatchDecisionRequest(StrictContractModel):
    """Human review decision bound to the exact reviewed diff digest."""

    decision: Literal["approve", "reject"]
    diff_digest: str = Field(min_length=64, max_length=64)
    decision_note: Optional[str] = Field(default=None, max_length=1000)


class CandidatePatchResponse(StrictContractModel):
    """Persisted candidate patch record."""

    patch_id: UUID
    baseline_run_id: UUID
    finding_id: Optional[UUID] = None
    baseline_commit_sha: CommitSha
    title: TitleStr
    unified_diff: str
    diff_digest: str
    status: PatchStatus
    decision_note: Optional[str] = None
    decided_by_user_id: Optional[UUID] = None
    decided_at: Optional[datetime] = None
    candidate_run_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime


class CandidatePatchListResponse(StrictContractModel):
    """List of candidate patches for a baseline run."""

    run_id: UUID
    items: list[CandidatePatchResponse]
    total: int = Field(ge=0)


class PatchCheckDelta(StrictContractModel):
    """Baseline vs. candidate comparison for an individual verification check."""

    name: str
    baseline_outcome: str
    candidate_outcome: Optional[str] = None
    delta: PatchComparisonVerdict


class PatchFindingDelta(StrictContractModel):
    """Baseline vs. candidate comparison for a finding identity."""

    rule_id: str
    file_path: str
    line: Optional[int] = None
    severity: str
    baseline_present: bool
    candidate_present: Optional[bool] = None
    classification: PatchComparisonVerdict


class PatchComparisonResponse(StrictContractModel):
    """Structured baseline-vs-candidate verification comparison."""

    patch: CandidatePatchResponse
    overall_verdict: PatchComparisonVerdict
    baseline_job_status: JobStatus
    baseline_test_outcome: TestOutcome
    candidate_job_status: Optional[JobStatus] = None
    candidate_test_outcome: Optional[TestOutcome] = None
    check_deltas: list[PatchCheckDelta]
    finding_deltas: list[PatchFindingDelta]
    summary: str
    limitations: list[str] = Field(default_factory=list)


GeneratedTestStatus = Literal[
    "proposed",
    "approved",
    "rejected",
    "verifying",
    "verified",
    "verification_failed",
    "blocked",
]


class GeneratedTestCreateRequest(StrictContractModel):
    """Request grounded AI test generation for a baseline verification run."""

    target_file_hint: Optional[str] = Field(default=None, max_length=500)


class GeneratedTestDecisionRequest(StrictContractModel):
    """Human approval or rejection bound to the exact generated test content digest."""

    decision: Literal["approve", "reject"]
    content_digest: str = Field(min_length=64, max_length=64)
    decision_note: Optional[str] = Field(default=None, max_length=1000)


class GeneratedTestResponse(StrictContractModel):
    """Persisted AI-generated test proposal and sandbox verification state."""

    test_id: UUID
    baseline_run_id: UUID
    baseline_commit_sha: CommitSha
    framework: str
    target_file_path: str
    test_file_path: str
    target_behavior: str
    rationale: str
    test_code: str
    content_digest: str
    source_references: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provider: str
    model: Optional[str] = None
    status: GeneratedTestStatus
    decision_note: Optional[str] = None
    decided_by_user_id: Optional[UUID] = None
    decided_at: Optional[datetime] = None
    candidate_run_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime


class GeneratedTestListResponse(StrictContractModel):
    """List of generated tests for a verification run."""

    run_id: UUID
    items: list[GeneratedTestResponse]
    total: int = Field(ge=0)


FlakyClassification = Literal[
    "suspected_flaky",
    "consistently_failing",
    "infrastructure_error",
    "stable_passing",
    "insufficient_sample",
]


class TestObservationHistoryItem(StrictContractModel):
    """Single observed test outcome from a verification run."""

    run_id: UUID
    commit_sha: CommitSha
    environment_key: str
    outcome: str
    observed_at: datetime


class FlakyTestSummary(StrictContractModel):
    """Deterministic history-based test stability classification."""

    repo_url: str
    test_nodeid: str
    classification: FlakyClassification
    sample_size: int = Field(ge=1)
    passed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    error_count: int = Field(ge=0)
    failure_rate: float = Field(ge=0.0, le=1.0)
    confidence: Literal["high", "medium", "low"]
    comparable_environments: int = Field(ge=1)
    comparable_commits: int = Field(ge=1)
    limitations: list[str] = Field(default_factory=list)
    history: list[TestObservationHistoryItem] = Field(default_factory=list)


class FlakyTestListResponse(StrictContractModel):
    """Flaky test detection results across comparable verification runs."""

    items: list[FlakyTestSummary]
    total: int = Field(ge=0)
