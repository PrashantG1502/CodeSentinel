"""Expand findings.title column to 256 characters to match contracts.

Revision ID: 20261215_0003
Revises: 20261215_0002
Create Date: 2026-12-15 18:40:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261215_0003"
down_revision = "20261215_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "findings",
        "title",
        existing_type=sa.String(length=200),
        type_=sa.String(length=256),
        existing_nullable=False,
    )


def downgrade() -> None:
    """Revert findings.title from VARCHAR(256) to VARCHAR(200).

    PostgreSQL will reject this operation if any existing row has a title
    longer than 200 characters. Inspect or resolve such rows before
    downgrading; this migration intentionally avoids silent data truncation.
    """
    op.alter_column(
        "findings",
        "title",
        existing_type=sa.String(length=256),
        type_=sa.String(length=200),
        existing_nullable=False,
    )
