"""Add verification_runs.workspace_id FK to workspaces with orphan cleanup.

Revision ID: 20261215_0004
Revises: 20261215_0003
Create Date: 2026-12-15 18:55:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261215_0004"
down_revision = "20261215_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Clean up dangling workspace_id references before adding FK to workspaces."""
    op.execute(
        sa.text(
            "UPDATE verification_runs "
            "SET workspace_id = NULL "
            "WHERE workspace_id IS NOT NULL "
            "AND NOT EXISTS ("
            "SELECT 1 FROM workspaces WHERE workspaces.id = verification_runs.workspace_id"
            ")"
        )
    )
    op.create_foreign_key(
        "fk_verification_runs_workspace_id_workspaces",
        "verification_runs",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Drop the verification_runs.workspace_id foreign key constraint."""
    op.drop_constraint(
        "fk_verification_runs_workspace_id_workspaces",
        "verification_runs",
        type_="foreignkey",
    )
