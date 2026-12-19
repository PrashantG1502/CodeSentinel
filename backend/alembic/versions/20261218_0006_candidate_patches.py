"""Add candidate_patches table for human-approved patch verification.

Revision ID: 20261218_0006
Revises: 20261216_0005
Create Date: 2026-12-18 22:10:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261218_0006"
down_revision = "20261216_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create candidate_patches table."""
    op.create_table(
        "candidate_patches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "baseline_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("verification_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "finding_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("findings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("baseline_commit_sha", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False),
        sa.Column("unified_diff", sa.Text(), nullable=False),
        sa.Column("diff_digest", sa.String(length=64), nullable=False),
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
    op.create_index(
        "ix_candidate_patches_baseline_run_id",
        "candidate_patches",
        ["baseline_run_id"],
    )
    op.create_index(
        "ix_candidate_patches_finding_id",
        "candidate_patches",
        ["finding_id"],
    )
    op.create_index(
        "ix_candidate_patches_owner_user_id",
        "candidate_patches",
        ["owner_user_id"],
    )


def downgrade() -> None:
    """Drop candidate_patches table."""
    op.drop_index("ix_candidate_patches_owner_user_id", table_name="candidate_patches")
    op.drop_index("ix_candidate_patches_finding_id", table_name="candidate_patches")
    op.drop_index("ix_candidate_patches_baseline_run_id", table_name="candidate_patches")
    op.drop_table("candidate_patches")
