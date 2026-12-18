"""Add generated_tests and test_case_observations tables.

Revision ID: 20261218_0007
Revises: 20261218_0006
Create Date: 2026-12-18 22:25:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261218_0007"
down_revision = "20261218_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create generated_tests and test_case_observations tables."""
    op.create_table(
        "generated_tests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "baseline_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("verification_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("baseline_commit_sha", sa.String(length=40), nullable=False),
        sa.Column("framework", sa.String(length=32), nullable=False),
        sa.Column("target_file_path", sa.String(length=512), nullable=False),
        sa.Column("test_file_path", sa.String(length=512), nullable=False),
        sa.Column("target_behavior", sa.String(length=1000), nullable=False),
        sa.Column("rationale", sa.String(length=2000), nullable=False),
        sa.Column("test_code", sa.Text(), nullable=False),
        sa.Column("unified_diff", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("source_references", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("limitations", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="proposed"),
        sa.Column("decision_note", sa.String(length=1000), nullable=True),
        sa.Column(
            "decided_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "candidate_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("verification_runs.id", ondelete="SET NULL"),
            nullable=True,
            unique=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_generated_tests_baseline_run_id", "generated_tests", ["baseline_run_id"])
    op.create_index("ix_generated_tests_owner_user_id", "generated_tests", ["owner_user_id"])

    op.create_table(
        "test_case_observations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("verification_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("repo_url", sa.String(length=512), nullable=False),
        sa.Column("commit_sha", sa.String(length=40), nullable=False),
        sa.Column("environment_key", sa.String(length=256), nullable=False),
        sa.Column("test_nodeid", sa.String(length=512), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_test_case_observations_run_id", "test_case_observations", ["run_id"])
    op.create_index("ix_test_case_observations_owner_user_id", "test_case_observations", ["owner_user_id"])
    op.create_index("ix_test_obs_repo_node", "test_case_observations", ["repo_url", "test_nodeid"])


def downgrade() -> None:
    """Drop generated_tests and test_case_observations tables."""
    op.drop_index("ix_test_obs_repo_node", table_name="test_case_observations")
    op.drop_index("ix_test_case_observations_owner_user_id", table_name="test_case_observations")
    op.drop_index("ix_test_case_observations_run_id", table_name="test_case_observations")
    op.drop_table("test_case_observations")

    op.drop_index("ix_generated_tests_owner_user_id", table_name="generated_tests")
    op.drop_index("ix_generated_tests_baseline_run_id", table_name="generated_tests")
    op.drop_table("generated_tests")
