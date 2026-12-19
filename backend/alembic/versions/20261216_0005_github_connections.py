"""Add github_connections table for encrypted GitHub OAuth tokens.

Revision ID: 20261216_0005
Revises: 20261215_0004
Create Date: 2026-12-16 22:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261216_0005"
down_revision = "20261215_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create github_connections table for encrypted GitHub OAuth credentials."""
    op.create_table(
        "github_connections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("github_user_id", sa.String(length=64), nullable=False),
        sa.Column("github_login", sa.String(length=255), nullable=False),
        sa.Column("scopes", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("encrypted_access_token", sa.Text(), nullable=False),
        sa.Column("token_type", sa.String(length=32), nullable=False, server_default="bearer"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_github_connections_github_user_id",
        "github_connections",
        ["github_user_id"],
    )


def downgrade() -> None:
    """Drop github_connections table and index."""
    op.drop_index("ix_github_connections_github_user_id", table_name="github_connections")
    op.drop_table("github_connections")
