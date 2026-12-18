"""Schemas for runner-only claim, heartbeat, and result submission endpoints."""

from __future__ import annotations

from typing import Optional

from pydantic import Field, field_validator, model_validator

from codesentinel_contracts.enums import (
    ACTIVE_RUNNER_JOB_STATUSES,
    RESULT_SUBMISSION_JOB_STATUSES,
    JobStatus,
    TestOutcome,
)
from codesentinel_contracts.limits import (
    MAX_CHECKS_PER_RUN,
    MAX_CHECKS_REQUESTED,
    MAX_FINDINGS_PER_RUN,
)
from codesentinel_contracts.results import Finding, RunMetrics, TestCheck
from codesentinel_contracts.validators import (
    AwareDatetime,
    CheckName,
    CommitSha,
    ErrorCodeStr,
    IdempotencyKey,
    LogExcerptStr,
    MessageStr,
    ProgressMessageStr,
    RunnerId,
    SafeRefName,
    SafeRepoUrl,
    StrictBoolean,
    StrictContractModel,
    StrictUUID,
    SummaryStr,
    TimeoutSecondsInt,
)


class RunnerClaimRequest(StrictContractModel):
    """Payload sent by a runner polling to claim the next queued verification run."""

    runner_id: RunnerId
    capabilities: list[CheckName] = Field(
        default_factory=list, max_length=MAX_CHECKS_REQUESTED
    )


class ClaimedRunPayload(StrictContractModel):
    """Pinned run specification returned to the claiming runner without secrets."""

    run_id: StrictUUID
    repo_url: SafeRepoUrl
    commit_sha: CommitSha
    branch: Optional[SafeRefName] = None
    checks_requested: list[CheckName] = Field(
        default_factory=list, max_length=MAX_CHECKS_REQUESTED
    )
    timeout_seconds: TimeoutSecondsInt
    claimed_at: AwareDatetime
    lease_expires_at: AwareDatetime
    candidate_patch_diff: Optional[str] = Field(
        default=None, max_length=200_000
    )

    @model_validator(mode="after")
    def validate_lease_window(self) -> ClaimedRunPayload:
        """Ensure lease_expires_at is strictly after claimed_at."""
        if self.lease_expires_at <= self.claimed_at:
            raise ValueError("lease_expires_at must be after claimed_at")
        return self


class RunnerClaimResponse(StrictContractModel):
    """Response payload for runner claim/poll endpoint."""

    claimed: StrictBoolean
    run: Optional[ClaimedRunPayload] = None

    @model_validator(mode="after")
    def validate_claim_state(self) -> RunnerClaimResponse:
        """Ensure run is present if and only if claimed is True."""
        if self.claimed and self.run is None:
            raise ValueError("run must be provided when claimed is True")
        if not self.claimed and self.run is not None:
            raise ValueError("run must be null when claimed is False")
        return self


class RunnerHeartbeatRequest(StrictContractModel):
    """Heartbeat and in-flight status update submitted by an active runner."""

    runner_id: RunnerId
    job_status: JobStatus
    timestamp: AwareDatetime
    progress_message: Optional[ProgressMessageStr] = None

    @field_validator("job_status")
    @classmethod
    def validate_active_job_status(cls, value: JobStatus) -> JobStatus:
        """Restrict heartbeats to active runner lifecycle states."""
        if value not in ACTIVE_RUNNER_JOB_STATUSES:
            allowed = ", ".join(sorted(status.value for status in ACTIVE_RUNNER_JOB_STATUSES))
            raise ValueError(f"heartbeat job_status must be one of: {allowed}")
        return value


class RunnerHeartbeatResponse(StrictContractModel):
    """Acknowledgement returned to the runner on heartbeat."""

    run_id: StrictUUID
    commit_sha: CommitSha
    job_status: JobStatus
    cancel_requested: StrictBoolean = False
    lease_expires_at: Optional[AwareDatetime] = None


class RunnerResultSubmissionRequest(StrictContractModel):
    """Terminal execution result payload submitted by the runner for a claimed run."""

    runner_id: RunnerId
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
    error_code: Optional[ErrorCodeStr] = None
    error_message: Optional[MessageStr] = None
    started_at: Optional[AwareDatetime] = None
    completed_at: AwareDatetime
    idempotency_key: Optional[IdempotencyKey] = None

    @field_validator("job_status")
    @classmethod
    def validate_terminal_submission_status(cls, value: JobStatus) -> JobStatus:
        """Restrict runner result submissions to terminal execution statuses."""
        if value not in RESULT_SUBMISSION_JOB_STATUSES:
            allowed = ", ".join(
                sorted(status.value for status in RESULT_SUBMISSION_JOB_STATUSES)
            )
            raise ValueError(f"result submission job_status must be one of: {allowed}")
        return value

    @model_validator(mode="after")
    def validate_timestamps(self) -> RunnerResultSubmissionRequest:
        """Ensure completed_at is not earlier than started_at when both exist."""
        if self.started_at is not None and self.completed_at < self.started_at:
            raise ValueError("completed_at cannot be earlier than started_at")
        return self


class RunnerResultSubmissionResponse(StrictContractModel):
    """Acknowledgement returned after recording a runner result submission."""

    run_id: StrictUUID
    commit_sha: CommitSha
    job_status: JobStatus
    test_outcome: TestOutcome
    accepted: StrictBoolean
    duplicate: StrictBoolean = False
    received_at: AwareDatetime
