"""esquema inicial da plataforma local

Revision ID: 0001
Revises:
Create Date: 2026-12-15 19:33:55.966329
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import secforge.store.db

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("type", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("subject_id", sa.String(length=128), nullable=True),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    with op.batch_alter_table("audit_events", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_audit_events_at"), ["at"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_audit_events_subject_id"), ["subject_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_audit_events_type"), ["type"], unique=False)

    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
    )
    op.create_table(
        "secrets",
        sa.Column("ref", sa.String(length=128), nullable=False),
        sa.Column("key_id", sa.String(length=16), nullable=False),
        sa.Column("nonce", sa.LargeBinary(length=12), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("updated_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.PrimaryKeyConstraint("ref", name=op.f("pk_secrets")),
    )
    op.create_table(
        "targets",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("project_id", sa.String(length=128), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("environment", sa.String(length=16), nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name=op.f("fk_targets_project_id_projects")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_targets")),
    )
    with op.batch_alter_table("targets", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_targets_project_id"), ["project_id"], unique=False)

    op.create_table(
        "scope_approvals",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column("valid_from", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("valid_until", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("revoked_at", secforge.store.db.UTCDateTime(length=32), nullable=True),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_id"], ["targets.id"], name=op.f("fk_scope_approvals_target_id_targets")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scope_approvals")),
    )
    with op.batch_alter_table("scope_approvals", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_scope_approvals_target_id"), ["target_id"], unique=False
        )

    op.create_table(
        "assessments",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("project_id", sa.String(length=128), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column("approval_id", sa.String(length=128), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("plan_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("updated_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("queued_at", secforge.store.db.UTCDateTime(length=32), nullable=True),
        sa.Column("started_at", secforge.store.db.UTCDateTime(length=32), nullable=True),
        sa.Column("finished_at", secforge.store.db.UTCDateTime(length=32), nullable=True),
        sa.Column("cancel_requested_at", secforge.store.db.UTCDateTime(length=32), nullable=True),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", secforge.store.db.UTCDateTime(length=32), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("report", sa.JSON(), nullable=True),
        sa.CheckConstraint(
            "state IN ('draft', 'planned', 'queued', 'running', 'cancelling', 'completed', 'partial', 'failed', 'cancelled', 'expired')",
            name=op.f("ck_assessments_state"),
        ),
        sa.ForeignKeyConstraint(
            ["approval_id"],
            ["scope_approvals.id"],
            name=op.f("fk_assessments_approval_id_scope_approvals"),
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["projects.id"], name=op.f("fk_assessments_project_id_projects")
        ),
        sa.ForeignKeyConstraint(
            ["target_id"], ["targets.id"], name=op.f("fk_assessments_target_id_targets")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessments")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_assessments_idempotency_key")),
    )
    with op.batch_alter_table("assessments", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_assessments_project_id"), ["project_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_assessments_state"), ["state"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_assessments_target_id_created_at"),
            ["target_id", "created_at"],
            unique=False,
        )

    op.create_table(
        "evidence",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("assessment_id", sa.String(length=128), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("expires_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["assessments.id"],
            name=op.f("fk_evidence_assessment_id_assessments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evidence")),
    )
    with op.batch_alter_table("evidence", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_evidence_assessment_id"), ["assessment_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_evidence_expires_at"), ["expires_at"], unique=False)

    op.create_table(
        "findings",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("assessment_id", sa.String(length=128), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("created_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("updated_at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "state IN ('candidate', 'needs_review', 'confirmed', 'false_positive', 'accepted_risk', 'resolved', 'reopened')",
            name=op.f("ck_findings_state"),
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["assessments.id"],
            name=op.f("fk_findings_assessment_id_assessments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_findings")),
    )
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_findings_assessment_id"), ["assessment_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_findings_fingerprint"), ["fingerprint"], unique=False)
        batch_op.create_index(batch_op.f("ix_findings_state"), ["state"], unique=False)

    op.create_table(
        "test_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("assessment_id", sa.String(length=128), nullable=False),
        sa.Column("test_id", sa.String(length=128), nullable=False),
        sa.Column("test_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("repetitions", sa.Integer(), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "status IN ('PASS', 'FAIL', 'INCONCLUSIVE', 'NOT_TESTED', 'NOT_APPLICABLE')",
            name=op.f("ck_test_results_status"),
        ),
        sa.CheckConstraint(
            "failures >= 0 AND failures <= repetitions", name=op.f("ck_test_results_failures")
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"],
            ["assessments.id"],
            name=op.f("fk_test_results_assessment_id_assessments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_test_results")),
        sa.UniqueConstraint(
            "assessment_id", "test_id", name=op.f("uq_test_results_assessment_id_test_id")
        ),
    )
    with op.batch_alter_table("test_results", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_test_results_assessment_id"), ["assessment_id"], unique=False
        )

    op.create_table(
        "finding_transitions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("finding_id", sa.String(length=128), nullable=False),
        sa.Column("from_state", sa.String(length=16), nullable=False),
        sa.Column("to_state", sa.String(length=16), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False),
        sa.Column("justification", sa.String(length=2000), nullable=False),
        sa.Column("at", secforge.store.db.UTCDateTime(length=32), nullable=False),
        sa.ForeignKeyConstraint(
            ["finding_id"],
            ["findings.id"],
            name=op.f("fk_finding_transitions_finding_id_findings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finding_transitions")),
    )
    with op.batch_alter_table("finding_transitions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_finding_transitions_finding_id"), ["finding_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("finding_transitions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_finding_transitions_finding_id"))

    op.drop_table("finding_transitions")
    with op.batch_alter_table("test_results", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_test_results_assessment_id"))

    op.drop_table("test_results")
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_findings_state"))
        batch_op.drop_index(batch_op.f("ix_findings_fingerprint"))
        batch_op.drop_index(batch_op.f("ix_findings_assessment_id"))

    op.drop_table("findings")
    with op.batch_alter_table("evidence", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_evidence_expires_at"))
        batch_op.drop_index(batch_op.f("ix_evidence_assessment_id"))

    op.drop_table("evidence")
    with op.batch_alter_table("assessments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_assessments_target_id_created_at"))
        batch_op.drop_index(batch_op.f("ix_assessments_state"))
        batch_op.drop_index(batch_op.f("ix_assessments_project_id"))

    op.drop_table("assessments")
    with op.batch_alter_table("scope_approvals", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_scope_approvals_target_id"))

    op.drop_table("scope_approvals")
    with op.batch_alter_table("targets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_targets_project_id"))

    op.drop_table("targets")
    op.drop_table("secrets")
    op.drop_table("projects")
    with op.batch_alter_table("audit_events", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_audit_events_type"))
        batch_op.drop_index(batch_op.f("ix_audit_events_subject_id"))
        batch_op.drop_index(batch_op.f("ix_audit_events_at"))

    op.drop_table("audit_events")
