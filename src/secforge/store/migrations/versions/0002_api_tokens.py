"""Tokens da API local (ADR-0021).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15 19:49:42.179004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import secforge.store.db

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "api_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("revoked_at", secforge.store.db.UTCDateTime(length=32), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_api_tokens")),
        sa.UniqueConstraint("token_sha256", name=op.f("uq_api_tokens_token_sha256")),
    )


def downgrade() -> None:
    op.drop_table("api_tokens")
