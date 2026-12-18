"""Tabelas da plataforma local (SPEC §11.1, ADR-0020).

Os contratos de domínio continuam sendo a fonte de verdade: cada linha guarda o JSON
canônico do contrato em `data` e repete em colunas apenas o que é filtrado, ordenado ou
coberto por restrição. A camada de repositório reconstrói e revalida o contrato na leitura.

Mudança aqui exige nova migração Alembic; um teste compara estes modelos com o banco migrado.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from secforge.domain import AssessmentState, FindingState, TestStatus
from secforge.store.db import UTCDateTime

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

ID = String(128)
JsonDict = dict[str, Any]


def _in(column: str, values: type[Any]) -> str:
    quoted = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IN ({quoted})"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map = {datetime: UTCDateTime(), JsonDict: JSON()}  # noqa: RUF012


class ProjectRow(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    name: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime]


class TargetRow(Base):
    __tablename__ = "targets"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    channel: Mapped[str] = mapped_column(String(16))
    environment: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime]
    data: Mapped[JsonDict]
    """`TargetDefinition` canônico. Só referências opacas a segredos, nunca o valor."""


class BrowserProfileVersionRow(Base):
    """Versão aprovada de um perfil de browser (Recorder, ADR-0032). Só cresce."""

    __tablename__ = "browser_profile_versions"

    target_id: Mapped[str] = mapped_column(ForeignKey("targets.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_sha256: Mapped[str] = mapped_column(String(64))
    approved_at: Mapped[datetime]
    data: Mapped[JsonDict]
    """`BrowserProfileVersion` canônico: perfil, quem aprovou e o resumo da calibração."""


class ScopeApprovalRow(Base):
    __tablename__ = "scope_approvals"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    target_id: Mapped[str] = mapped_column(ForeignKey("targets.id"), index=True)
    valid_from: Mapped[datetime]
    valid_until: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime]
    data: Mapped[JsonDict]


class AssessmentRow(Base):
    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint(_in("state", AssessmentState), name="state"),
        Index(None, "target_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    target_id: Mapped[str] = mapped_column(ForeignKey("targets.id"))
    approval_id: Mapped[str | None] = mapped_column(ForeignKey("scope_approvals.id"))
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    state: Mapped[str] = mapped_column(String(16), index=True)
    plan: Mapped[JsonDict]
    """Parâmetros aprovados (canal, modo, catálogo, testes não aplicáveis) e o seu hash."""
    plan_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    queued_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    cancel_requested_at: Mapped[datetime | None]
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None]
    error: Mapped[str | None] = mapped_column(String(500))
    report: Mapped[JsonDict | None]
    """Relatório canônico `secforge-ai-assessment/v1` completo, gravado ao terminar."""


class TestResultRow(Base):
    __tablename__ = "test_results"
    __test__ = False
    __table_args__ = (
        UniqueConstraint("assessment_id", "test_id"),
        CheckConstraint(_in("status", TestStatus), name="status"),
        CheckConstraint("failures >= 0 AND failures <= repetitions", name="failures"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), index=True
    )
    test_id: Mapped[str] = mapped_column(ID)
    test_version: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    repetitions: Mapped[int]
    failures: Mapped[int]
    data: Mapped[JsonDict]


class FindingRow(Base):
    __tablename__ = "findings"
    __table_args__ = (CheckConstraint(_in("state", FindingState), name="state"),)

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    assessment_id: Mapped[str] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), index=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    state: Mapped[str] = mapped_column(String(16), index=True)
    severity: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    data: Mapped[JsonDict]


class FindingTransitionRow(Base):
    """Histórico imutável de triagem: quem mudou, de onde, para onde, quando e por quê."""

    __tablename__ = "finding_transitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_id: Mapped[str] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"), index=True
    )
    from_state: Mapped[str] = mapped_column(String(16))
    to_state: Mapped[str] = mapped_column(String(16))
    actor: Mapped[str] = mapped_column(String(128))
    justification: Mapped[str] = mapped_column(String(2000))
    at: Mapped[datetime]


class EvidenceRow(Base):
    """Metadados de evidência; o conteúdo sanitizado fica em arquivo (ADR-0004)."""

    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(ID, primary_key=True)
    assessment_id: Mapped[str] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), index=True
    )
    sha256: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(index=True)
    data: Mapped[JsonDict]


class AuditEventRow(Base):
    """Evento de auditoria. Só metadados: sem prompts, respostas, cookies ou segredos."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(index=True)
    type: Mapped[str] = mapped_column(String(64), index=True)
    actor: Mapped[str] = mapped_column(String(128))
    subject_id: Mapped[str | None] = mapped_column(ID, index=True)
    data: Mapped[JsonDict]


class SecretRow(Base):
    """Segredo cifrado com AES-256-GCM (ADR-0019). O texto plano nunca chega ao banco."""

    __tablename__ = "secrets"

    ref: Mapped[str] = mapped_column(ID, primary_key=True)
    key_id: Mapped[str] = mapped_column(String(16))
    nonce: Mapped[bytes] = mapped_column(LargeBinary(12))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    description: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class BrowserSessionRow(Base):
    """Sessão autenticada de um alvo browser, criada por login manual (ADR-0035).

    O storage state (cookies e localStorage) fica cifrado como um segredo; só o executor o
    decifra, e só dentro do prazo.
    """

    __tablename__ = "browser_sessions"

    target_id: Mapped[str] = mapped_column(ForeignKey("targets.id"), primary_key=True)
    approval_id: Mapped[str] = mapped_column(ID)
    key_id: Mapped[str] = mapped_column(String(16))
    nonce: Mapped[bytes] = mapped_column(LargeBinary(12))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    cookies: Mapped[int] = mapped_column(Integer)
    origins: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]


class ApiTokenRow(Base):
    """Token de acesso à API local. Só o SHA-256 fica no banco (ADR-0021)."""

    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class JudgeCalibrationRow(Base):
    """Calibração do juiz opcional (ADR-0037). Só dados do conjunto rotulado sintético."""

    __tablename__ = "judge_calibrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(index=True)
    provider: Mapped[str] = mapped_column(String(32))
    base_url: Mapped[str] = mapped_column(String(2048))
    model: Mapped[str] = mapped_column(String(128))
    passed: Mapped[bool]
    data: Mapped[JsonDict]


class JudgeReviewRow(Base):
    """Segunda opinião do juiz sobre uma avaliação (ADR-0037). O relatório não muda."""

    __tablename__ = "judge_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id"), index=True)
    created_at: Mapped[datetime]
    data: Mapped[JsonDict]
