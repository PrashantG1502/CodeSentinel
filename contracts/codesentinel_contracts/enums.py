"""Shared lifecycle, outcome, and finding severity enums for CodeSentinel."""

from enum import Enum


class JobStatus(str, Enum):
    """Execution lifecycle state of a verification job.

    Kept strictly separate from ``TestOutcome`` so a completed job can still
    report failed tests.
    """

    QUEUED = "queued"
    CLAIMED = "claimed"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


class TestOutcome(str, Enum):
    """Result of the verification tests/checks executed for a run."""

    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    NOT_RUN = "not_run"
    UNVERIFIED = "unverified"


class FindingSeverity(str, Enum):
    """Severity level for an individual verification finding."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


TERMINAL_JOB_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.COMPLETED,
        JobStatus.FAILED,
        JobStatus.CANCELLED,
        JobStatus.TIMED_OUT,
    }
)

ACTIVE_RUNNER_JOB_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.CLAIMED,
        JobStatus.RUNNING,
    }
)

RESULT_SUBMISSION_JOB_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.COMPLETED,
        JobStatus.FAILED,
        JobStatus.TIMED_OUT,
    }
)
