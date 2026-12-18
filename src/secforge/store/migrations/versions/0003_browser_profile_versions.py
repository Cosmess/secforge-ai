"""Versões de perfis de browser aprovadas pelo Recorder (ADR-0032).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-18 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import secforge.store.db

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "browser_profile_versions",
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("profile_sha256", sa.String(length=64), nullable=False),
        sa.Column("approved_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name=op.f("fk_browser_profile_versions_target_id_targets"),
        ),
        sa.PrimaryKeyConstraint("target_id", "version", name=op.f("pk_browser_profile_versions")),
    )


def downgrade() -> None:
    op.drop_table("browser_profile_versions")
