"""Schemas for public verification run creation, status, and cancellation."""

from __future__ import annotations

from typing import Optional

from pydantic import Field, model_validator

from codesentinel_contracts.enums import JobStatus, TestOutcome
from codesentinel_contracts.limits import (
    DEFAULT_TIMEOUT_SECONDS,
    MAX_CHECKS_REQUESTED,
)
from codesentinel_contracts.validators import (
    AwareDatetime,
    CheckName,
    CommitSha,
    ErrorCodeStr,
    IdempotencyKey,
    MessageStr,
    RunnerId,
    SafeRefName,
    SafeRepoUrl,
    StrictContractModel,
    StrictUUID,
    TimeoutSecondsInt,
)


class RunCreateRequest(StrictContractModel):
    """Request payload for POST /api/v1/runs."""

    repo_url: SafeRepoUrl
    commit_sha: CommitSha
    branch: Optional[SafeRefName] = None
    checks_requested: list[CheckName] = Field(
        default_factory=list, max_length=MAX_CHECKS_REQUESTED
    )
    timeout_seconds: TimeoutSecondsInt = DEFAULT_TIMEOUT_SECONDS
    workspace_id: Optional[StrictUUID] = None
    idempotency_key: Optional[IdempotencyKey] = None


class RunCreateResponse(StrictContractModel):
    """Response payload for POST /api/v1/runs."""

    run_id: StrictUUID
    commit_sha: CommitSha
    job_status: JobStatus
    test_outcome: TestOutcome
    created_at: AwareDatetime


class RunStatusResponse(StrictContractModel):
    """Response payload for GET /api/v1/runs/{run_id}."""

    run_id: StrictUUID
    repo_url: SafeRepoUrl
    commit_sha: CommitSha
    branch: Optional[SafeRefName] = None
    job_status: JobStatus
    test_outcome: TestOutcome
    runner_id: Optional[RunnerId] = None
    error_code: Optional[ErrorCodeStr] = None
    error_message: Optional[MessageStr] = None
    created_at: AwareDatetime
    claimed_at: Optional[AwareDatetime] = None
    started_at: Optional[AwareDatetime] = None
    last_heartbeat_at: Optional[AwareDatetime] = None
    completed_at: Optional[AwareDatetime] = None
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def validate_lifecycle_timestamps(self) -> RunStatusResponse:
        """Validate monotonic ordering of lifecycle timestamps when present."""
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot be earlier than created_at")
        if (
            self.started_at is not None
            and self.completed_at is not None
            and self.completed_at < self.started_at
        ):
            raise ValueError("completed_at cannot be earlier than started_at")
        return self


class RunCancelResponse(StrictContractModel):
    """Response payload for POST /api/v1/runs/{run_id}/cancel."""

    run_id: StrictUUID
    commit_sha: CommitSha
    job_status: JobStatus
    test_outcome: TestOutcome
    cancelled_at: AwareDatetime
