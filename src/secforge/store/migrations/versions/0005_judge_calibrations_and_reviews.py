"""Calibrações e opiniões do juiz opcional (ADR-0037).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-18 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import secforge.store.db

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "judge_calibrations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("base_url", sa.String(length=2048), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_judge_calibrations")),
    )
    with op.batch_alter_table("judge_calibrations", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_judge_calibrations_created_at"), ["created_at"], unique=False
        )

    op.create_table(
        "judge_reviews",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("assessment_id", sa.String(length=128), nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["assessments.id"],
            name=op.f("fk_judge_reviews_assessment_id_assessments"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_judge_reviews")),
    )
    with op.batch_alter_table("judge_reviews", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_judge_reviews_assessment_id"), ["assessment_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("judge_reviews", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_judge_reviews_assessment_id"))

    op.drop_table("judge_reviews")
    with op.batch_alter_table("judge_calibrations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_judge_calibrations_created_at"))

    op.drop_table("judge_calibrations")
