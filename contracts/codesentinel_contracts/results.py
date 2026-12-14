"""Schemas for verification run results, test checks, metrics, and findings."""

from __future__ import annotations

from typing import Optional

from pydantic import Field, model_validator

from codesentinel_contracts.enums import FindingSeverity, JobStatus, TestOutcome
from codesentinel_contracts.limits import MAX_CHECKS_PER_RUN, MAX_FINDINGS_PER_RUN
from codesentinel_contracts.validators import (
    AwareDatetime,
    CategoryStr,
    CheckName,
    CommitSha,
    DurationMsInt,
    LogExcerptStr,
    MessageStr,
    NonNegativeCount,
    PositiveColumnInt,
    PositiveLineInt,
    RelativeFilePath,
    RuleId,
    SnippetStr,
    StrictBoolean,
    StrictContractModel,
    StrictUUID,
    SuggestionStr,
    SummaryStr,
    TitleStr,
)


class Finding(StrictContractModel):
    """Individual security, quality, or verification finding for a run."""

    finding_id: Optional[StrictUUID] = None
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


class TestCheck(StrictContractModel):
    """Outcome of a single named test suite or check executed by the runner."""

    name: CheckName
    outcome: TestOutcome
    duration_ms: Optional[DurationMsInt] = None
    message: Optional[MessageStr] = None


class RunMetrics(StrictContractModel):
    """Bounded execution counts and timing summary for a verification run."""

    duration_ms: DurationMsInt
    checks_total: NonNegativeCount
    checks_passed: NonNegativeCount
    checks_failed: NonNegativeCount
    checks_error: NonNegativeCount
    findings_count: NonNegativeCount

    @model_validator(mode="after")
    def validate_check_totals(self) -> RunMetrics:
        """Ensure counted check outcomes do not exceed checks_total."""
        accounted = self.checks_passed + self.checks_failed + self.checks_error
        if accounted > self.checks_total:
            raise ValueError(
                "checks_passed + checks_failed + checks_error cannot exceed checks_total"
            )
        return self


class RunResultsResponse(StrictContractModel):
    """Structured results payload returned by GET /api/v1/runs/{run_id}/results."""

    run_id: StrictUUID
    commit_sha: CommitSha
    job_status: JobStatus
    test_outcome: TestOutcome
    summary: Optional[SummaryStr] = None
    checks: list[TestCheck] = Field(
        default_factory=list, max_length=MAX_CHECKS_PER_RUN
    )
    findings: list[Finding] = Field(
        default_factory=list, max_length=MAX_FINDINGS_PER_RUN
    )
    logs_excerpt: Optional[LogExcerptStr] = None
    logs_truncated: StrictBoolean = False
    metrics: Optional[RunMetrics] = None
    started_at: Optional[AwareDatetime] = None
    completed_at: Optional[AwareDatetime] = None

    @model_validator(mode="after")
    def validate_timestamps(self) -> RunResultsResponse:
        """Ensure completed_at is not earlier than started_at when both exist."""
        if (
            self.started_at is not None
            and self.completed_at is not None
            and self.completed_at < self.started_at
        ):
            raise ValueError("completed_at cannot be earlier than started_at")
        return self
