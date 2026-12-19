"""SQLAlchemy 2.x PostgreSQL models for CodeSentinel."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID, uuid4

from codesentinel_contracts.enums import JobStatus, TestOutcome
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    Uuid,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UTCDateTime(TypeDecorator):
    """Timezone-aware DateTime that preserves UTC awareness on SQLite."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Optional[datetime], dialect: Any) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: Optional[datetime], dialect: Any) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


UUID_TYPE = PG_UUID(as_uuid=True).with_variant(Uuid(as_uuid=True), "sqlite")
JSONB_TYPE = JSONB().with_variant(JSON(), "sqlite")


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for all PostgreSQL models."""


class User(Base):
    """Placeholder user entity for post-demo OAuth identity integration."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    auth_provider: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    provider_subject: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    workspaces: Mapped[list[Workspace]] = relationship(back_populates="owner")
    runs: Mapped[list[VerificationRun]] = relationship(back_populates="owner")
    github_connection: Mapped[Optional[GitHubConnection]] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )


class GitHubConnection(Base):
    """Encrypted OAuth token and identity binding for an authorized GitHub account."""

    __tablename__ = "github_connections"

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    github_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    github_login: Mapped[str] = mapped_column(String(255), nullable=False)
    scopes: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    encrypted_access_token: Mapped[str] = mapped_column(Text, nullable=False)
    token_type: Mapped[str] = mapped_column(String(32), nullable=False, default="bearer")
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    user: Mapped[User] = relationship(back_populates="github_connection")


class Workspace(Base):
    """Placeholder workspace entity for future multi-tenant project scoping."""

    __tablename__ = "workspaces"

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    owner_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    owner: Mapped[Optional[User]] = relationship(back_populates="workspaces")


class VerificationRun(Base):
    """Persistent verification job record tracking lifecycle and pinned commit SHA."""

    __tablename__ = "verification_runs"
    __table_args__ = (
        Index("ix_verification_runs_status_created", "job_status", "created_at"),
        Index(
            "uq_verification_runs_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("workspaces.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    owner_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    repo_url: Mapped[str] = mapped_column(String(512), nullable=False)
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    branch: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    checks_requested: Mapped[list[str]] = mapped_column(
        JSONB_TYPE, nullable=False, default=list
    )
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)

    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)

    job_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=JobStatus.QUEUED.value
    )
    test_outcome: Mapped[str] = mapped_column(
        String(32), nullable=False, default=TestOutcome.NOT_RUN.value
    )

    runner_id: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, index=True
    )
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True, index=True
    )
    cancel_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    claimed_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True
    )
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    owner: Mapped[Optional[User]] = relationship(back_populates="runs")
    result: Mapped[Optional[RunResult]] = relationship(
        back_populates="run",
        uselist=False,
        cascade="all, delete-orphan",
    )
    finding_records: Mapped[list[FindingRecord]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="FindingRecord.created_at.asc()",
    )
    ai_analysis: Mapped[Optional[RunAiAnalysis]] = relationship(
        back_populates="run",
        uselist=False,
        cascade="all, delete-orphan",
    )


class FindingRecord(Base):
    """Persistent normalized verification or AI-generated finding row."""

    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_findings_run_status", "run_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_id: Mapped[str] = mapped_column(String(128), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    message: Mapped[str] = mapped_column(String(2000), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    line: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    column: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    snippet: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    suggestion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="runner")
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_fact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    resolution_note: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    resolved_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    run: Mapped[VerificationRun] = relationship(back_populates="finding_records")


class RunAiAnalysis(Base):
    """Persisted post-run AI analysis separating verified facts from AI suggestions."""

    __tablename__ = "run_ai_analyses"

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    analysis_status: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    verified_facts: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB_TYPE, nullable=False, default=list
    )
    rejected_ungrounded_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    diagnostic_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    run: Mapped[VerificationRun] = relationship(back_populates="ai_analysis")


class RunResult(Base):
    """Structured runner output persisted for a verification run."""

    __tablename__ = "run_results"

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    run_id: Mapped[UUID] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    runner_id: Mapped[str] = mapped_column(String(128), nullable=False)
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    job_status: Mapped[str] = mapped_column(String(32), nullable=False)
    test_outcome: Mapped[str] = mapped_column(String(32), nullable=False)

    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    checks: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB_TYPE, nullable=False, default=list
    )
    findings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB_TYPE, nullable=False, default=list
    )
    logs_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    logs_truncated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    metrics: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB_TYPE, nullable=True
    )

    submission_idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    submission_digest: Mapped[str] = mapped_column(String(64), nullable=False)

    started_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True
    )
    completed_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False
    )
    received_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    run: Mapped[VerificationRun] = relationship(back_populates="result")


class CandidatePatch(Base):
    """Persisted candidate unified-diff patch with human approval and verification state."""

    __tablename__ = "candidate_patches"

    id: Mapped[UUID] = mapped_column(
        UUID_TYPE, primary_key=True, default=uuid4
    )
    baseline_run_id: Mapped[UUID] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    finding_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("findings.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    owner_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    baseline_commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    unified_diff: Mapped[str] = mapped_column(Text, nullable=False)
    diff_digest: Mapped[str] = mapped_column(String(64), nullable=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="proposed")
    decision_note: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    decided_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_at: Mapped[Optional[datetime]] = mapped_column(
        UTCDateTime(), nullable=True
    )
    candidate_run_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )


class GeneratedTest(Base):
    """Persisted AI-generated test proposal with human approval and sandbox execution state."""

    __tablename__ = "generated_tests"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    baseline_run_id: Mapped[UUID] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    baseline_commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    framework: Mapped[str] = mapped_column(String(32), nullable=False)
    target_file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    test_file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    target_behavior: Mapped[str] = mapped_column(String(1000), nullable=False)
    rationale: Mapped[str] = mapped_column(String(2000), nullable=False)
    test_code: Mapped[str] = mapped_column(Text, nullable=False)
    unified_diff: Mapped[str] = mapped_column(Text, nullable=False)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    source_references: Mapped[list[str]] = mapped_column(
        JSONB_TYPE, nullable=False, default=list
    )
    limitations: Mapped[list[str]] = mapped_column(
        JSONB_TYPE, nullable=False, default=list
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="proposed")
    decision_note: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    decided_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    candidate_run_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )


class TestCaseObservation(Base):
    """Per-test-case / per-check observation recorded across comparable runs for flaky detection."""

    __tablename__ = "test_case_observations"
    __table_args__ = (
        Index("ix_test_obs_repo_node", "repo_url", "test_nodeid"),
        UniqueConstraint("run_id", "test_nodeid", name="uq_test_obs_run_node"),
    )

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(
        UUID_TYPE,
        ForeignKey("verification_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[Optional[UUID]] = mapped_column(
        UUID_TYPE,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    repo_url: Mapped[str] = mapped_column(String(512), nullable=False)
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    environment_key: Mapped[str] = mapped_column(String(256), nullable=False)
    test_nodeid: Mapped[str] = mapped_column(String(512), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
