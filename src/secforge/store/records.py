"""Registros devolvidos pelo repositório que não são contratos do relatório canônico."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field, StringConstraints

from secforge.domain import AssessmentState, AuditEventType, FindingState
from secforge.domain.base import AwareDatetime, Identifier, Sha256Hex, ShortText, StrictModel
from secforge.domain.profile import BrowserProfile
from secforge.domain.recorder import CalibrationCheck

Actor = Annotated[str, StringConstraints(min_length=1, max_length=128)]
Justification = Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class Project(StrictModel):
    id: Identifier
    name: ShortText
    description: Annotated[str, StringConstraints(max_length=20_000)] = ""
    created_at: AwareDatetime


class Assessment(StrictModel):
    """Estado operacional de uma avaliação. O resultado fica no relatório canônico."""

    id: Identifier
    project_id: Identifier
    target_id: Identifier
    approval_id: Identifier | None
    idempotency_key: Annotated[str, StringConstraints(min_length=8, max_length=128)]
    state: AssessmentState
    plan: dict[str, Any]
    plan_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    created_at: AwareDatetime
    updated_at: AwareDatetime
    queued_at: AwareDatetime | None = None
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None
    cancel_requested_at: AwareDatetime | None = None
    error: ShortText | None = None


class FindingTransition(StrictModel):
    finding_id: Identifier
    from_state: FindingState
    to_state: FindingState
    actor: Actor
    justification: Justification
    at: AwareDatetime


class AuditEvent(StrictModel):
    id: Annotated[int, Field(ge=1)]
    at: AwareDatetime
    type: AuditEventType
    actor: Actor
    subject_id: Identifier | None
    data: dict[str, Any]


class BrowserProfileVersion(StrictModel):
    """Perfil de browser aprovado pelo operador depois de uma calibração bem-sucedida."""

    target_id: Identifier
    version: Annotated[int, Field(ge=1)]
    profile: BrowserProfile
    profile_sha256: Sha256Hex
    approved_at: AwareDatetime
    approved_by: Actor
    calibration: tuple[CalibrationCheck, ...]


class BrowserSessionInfo(StrictModel):
    """O que se pode mostrar de uma sessão autenticada: nunca cookies nem valores (ADR-0035)."""

    target_id: Identifier
    approval_id: Identifier
    cookies: Annotated[int, Field(ge=0)]
    origins: Annotated[int, Field(ge=0)]
    created_at: AwareDatetime
    expires_at: AwareDatetime


class SecretInfo(StrictModel):
    """Metadados de um segredo. O valor nunca sai do repositório por aqui."""

    ref: Identifier
    description: Annotated[str, StringConstraints(max_length=500)] = ""
    created_at: AwareDatetime
    updated_at: AwareDatetime
    used_by: tuple[Identifier, ...] = ()
    """Alvos que referenciam o segredo (`secret_refs`); enquanto houver algum, ele não é apagado."""
