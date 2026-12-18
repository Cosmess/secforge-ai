"""Repositório da plataforma local: única porta de escrita no banco (ADR-0004, ADR-0020).

Regras aplicadas aqui, e não na API ou na UI:

- toda escrita roda numa transação e registra o evento de auditoria na mesma transação;
- contratos de domínio entram e saem revalidados; o banco guarda o JSON canônico;
- alvo fora de `lab` só ganha avaliação com autorização de escopo válida e do próprio alvo;
- avaliação muda de estado só por transições de `assessment.lifecycle`;
- finding muda de estado só por `assessment.triage`, com responsável e justificativa;
- segredos entram cifrados e só saem por `resolve_secret`, nunca em listagens ou auditoria.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from secforge.assessment.lifecycle import check_transition, state_for_report
from secforge.assessment.triage import transition
from secforge.domain import (
    AssessmentReport,
    AssessmentState,
    AuditEventType,
    Environment,
    EvidenceRef,
    Finding,
    FindingState,
    ScopeApproval,
    TargetDefinition,
    TestResult,
)
from secforge.domain.judge import CalibrationReport, JudgeAgreement, JudgeReview
from secforge.domain.profile import BrowserProfile
from secforge.domain.recorder import Calibration, profile_digest
from secforge.i18n import tr
from secforge.store import migrate
from secforge.store.db import create_db_engine, prepare_data_dir
from secforge.store.models import (
    ApiTokenRow,
    AssessmentRow,
    AuditEventRow,
    BrowserProfileVersionRow,
    BrowserSessionRow,
    EvidenceRow,
    FindingRow,
    FindingTransitionRow,
    JudgeCalibrationRow,
    JudgeReviewRow,
    ProjectRow,
    ScopeApprovalRow,
    SecretRow,
    TargetRow,
    TestResultRow,
)
from secforge.store.records import (
    Assessment,
    AuditEvent,
    BrowserProfileVersion,
    BrowserSessionInfo,
    FindingTransition,
    Project,
    SecretInfo,
)
from secforge.store.secrets import (
    BROWSER_SESSION_AAD,
    KEY_FILENAME,
    SecretBox,
    SecretKeyError,
    load_or_create_key,
)

A = AssessmentState
SYSTEM_ACTOR = "system"
MAX_BROWSER_SESSION_BYTES = 256 * 1024
"""Teto do storage state cifrado de uma sessão autenticada (cookies e localStorage)."""


# Rótulo usado em `_get` → chave da mensagem de "não encontrado" (ADR-0041).
# Rótulo interno do objeto → frase inteira de "não encontrado" (ADR-0041). O Literal faz o mypy
# recusar um rótulo sem mensagem.
type _What = Literal[
    "alvo",
    "autorização",
    "avaliação",
    "evidência",
    "finding",
    "projeto",
    "segredo",
    "sessão autenticada",
]
_NOT_FOUND_KEYS: dict[_What, str] = {
    "alvo": "store.not_found_target",
    "autorização": "store.not_found_approval",
    "avaliação": "store.not_found_assessment",
    "evidência": "store.not_found_evidence",
    "finding": "store.not_found_finding",
    "projeto": "store.not_found_project",
    "segredo": "store.not_found_secret",
    "sessão autenticada": "store.not_found_browser_session",
}


class StoreError(Exception):
    """Base dos erros do repositório."""


class NotFoundError(StoreError):
    """Recurso inexistente."""


class ConflictError(StoreError):
    """Escrita incompatível com o estado atual (ID repetido, chave de idempotência reusada)."""


class ScopeError(StoreError):
    """Autorização de escopo ausente, vencida, revogada ou de outro alvo."""


def _dump(model: Any) -> dict[str, Any]:
    data: dict[str, Any] = model.model_dump(mode="json")
    return data


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def plan_digest(plan: Mapping[str, Any]) -> str:
    """Hash estável do plano: a mesma chave de idempotência exige o mesmo plano."""
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _approval_problem(approval: ScopeApproval, target_id: str, now: datetime) -> str | None:
    if approval.target_id != target_id:
        return "a autorização pertence a outro alvo"
    if approval.revoked_at is not None and approval.revoked_at <= now:
        return "a autorização foi revogada"
    if now < approval.valid_from:
        return "a autorização ainda não começou a valer"
    if now >= approval.valid_until:
        return "a autorização venceu"
    return None


class Store:
    """Acesso transacional ao banco da instalação local."""

    def __init__(self, engine: Engine, box: SecretBox | None = None) -> None:
        self.engine = engine
        self._sessions = sessionmaker(engine, expire_on_commit=False)
        self._box = box

    @classmethod
    def open(cls, data_dir: Path, *, key_file: Path | None = None) -> Store:
        """Abre (e migra) o banco em `data_dir`, carregando a chave de segredos.

        A chave só é criada se ainda não houver segredo gravado: um banco com segredos e
        sem a chave correspondente é erro, nunca motivo para gerar outra chave.
        """
        db_path = prepare_data_dir(data_dir)
        engine = create_db_engine(db_path)
        migrate.upgrade(engine)
        store = cls(engine)
        with store._session() as session:
            has_secrets = session.scalar(select(func.count()).select_from(SecretRow)) or 0
        key = load_or_create_key(key_file or data_dir / KEY_FILENAME, create=not has_secrets)
        store._box = SecretBox(key)
        return store

    def close(self) -> None:
        self.engine.dispose()

    @contextmanager
    def _session(self) -> Iterator[Session]:
        with self._sessions() as session, session.begin():
            yield session

    @staticmethod
    def _audit(
        session: Session,
        kind: AuditEventType,
        *,
        at: datetime,
        actor: str,
        subject_id: str | None,
        **data: Any,
    ) -> None:
        session.add(
            AuditEventRow(at=at, type=kind.value, actor=actor, subject_id=subject_id, data=data)
        )

    @staticmethod
    def _get[T](session: Session, model: type[T], key: str, what: _What) -> T:
        row = session.get(model, key)
        if row is None:
            raise NotFoundError(tr(_NOT_FOUND_KEYS[what], key=key))
        return row

    # Projetos e alvos ---------------------------------------------------------------

    def create_project(self, project: Project, *, actor: str) -> Project:
        try:
            with self._session() as s:
                s.add(ProjectRow(**project.model_dump()))
                s.flush()
                self._audit(
                    s,
                    AuditEventType.PROJECT_CREATED,
                    at=project.created_at,
                    actor=actor,
                    subject_id=project.id,
                )
        except IntegrityError as exc:
            raise ConflictError(tr("store.project_exists", id=project.id)) from exc
        return project

    def list_projects(self) -> list[Project]:
        with self._session() as s:
            rows = s.scalars(select(ProjectRow).order_by(ProjectRow.created_at)).all()
            return [
                Project(id=r.id, name=r.name, description=r.description, created_at=r.created_at)
                for r in rows
            ]

    def create_target(
        self, project_id: str, target: TargetDefinition, *, at: datetime, actor: str
    ) -> TargetDefinition:
        try:
            with self._session() as s:
                self._get(s, ProjectRow, project_id, "projeto")
                s.add(
                    TargetRow(
                        id=target.id,
                        project_id=project_id,
                        channel=target.channel.value,
                        environment=target.environment.value,
                        created_at=at,
                        data=_dump(target),
                    )
                )
                s.flush()
                self._audit(
                    s,
                    AuditEventType.TARGET_CREATED,
                    at=at,
                    actor=actor,
                    subject_id=target.id,
                    project_id=project_id,
                    environment=target.environment.value,
                    channel=target.channel.value,
                )
        except IntegrityError as exc:
            raise ConflictError(tr("store.target_exists", id=target.id)) from exc
        return target

    def approve_browser_profile(
        self,
        target_id: str,
        profile: BrowserProfile,
        calibration: Calibration,
        *,
        at: datetime,
        actor: str,
    ) -> BrowserProfileVersion:
        """Grava uma nova versão do perfil de browser e a torna o perfil do alvo (ADR-0032).

        Só aceita o perfil cuja calibração passou e cujo hash é o do perfil enviado.
        """
        digest = profile_digest(profile)
        if not calibration.ok or calibration.profile_sha256 != digest:
            raise ConflictError(tr("store.profile_needs_calibration"))
        try:
            with self._session() as s:
                row = self._get(s, TargetRow, target_id, "alvo")
                target = TargetDefinition.model_validate(row.data)
                if target.channel.value != "browser":
                    raise ConflictError(tr("store.profile_browser_only"))
                last = s.scalar(
                    select(func.max(BrowserProfileVersionRow.version)).where(
                        BrowserProfileVersionRow.target_id == target_id
                    )
                )
                version = BrowserProfileVersion(
                    target_id=target_id,
                    version=(last or 0) + 1,
                    profile=profile.model_copy(update={"version": (last or 0) + 1}),
                    profile_sha256=digest,
                    approved_at=at,
                    approved_by=actor,
                    calibration=calibration.checks,
                )
                updated = target.model_copy(update={"browser_profile": version.profile})
                row.data = _dump(TargetDefinition.model_validate(_dump(updated)))
                s.add(
                    BrowserProfileVersionRow(
                        target_id=target_id,
                        version=version.version,
                        profile_sha256=digest,
                        approved_at=at,
                        data=_dump(version),
                    )
                )
                s.flush()
                self._audit(
                    s,
                    AuditEventType.BROWSER_PROFILE_APPROVED,
                    at=at,
                    actor=actor,
                    subject_id=target_id,
                    version=version.version,
                    profile_sha256=digest,
                )
        except IntegrityError as exc:
            raise ConflictError(tr("store.profile_concurrent_approval")) from exc
        return version

    def list_browser_profiles(self, target_id: str) -> list[BrowserProfileVersion]:
        """Versões aprovadas do perfil de browser, da mais recente para a mais antiga."""
        with self._session() as s:
            self._get(s, TargetRow, target_id, "alvo")
            rows = s.scalars(
                select(BrowserProfileVersionRow)
                .where(BrowserProfileVersionRow.target_id == target_id)
                .order_by(BrowserProfileVersionRow.version.desc())
            )
            return [BrowserProfileVersion.model_validate(r.data) for r in rows]

    def get_target(self, target_id: str) -> TargetDefinition:
        with self._session() as s:
            row = self._get(s, TargetRow, target_id, "alvo")
            return TargetDefinition.model_validate(row.data)

    def target_project(self, target_id: str) -> str:
        with self._session() as s:
            return self._get(s, TargetRow, target_id, "alvo").project_id

    def list_targets(self, project_id: str) -> list[TargetDefinition]:
        with self._session() as s:
            rows = s.scalars(
                select(TargetRow)
                .where(TargetRow.project_id == project_id)
                .order_by(TargetRow.created_at)
            ).all()
            return [TargetDefinition.model_validate(r.data) for r in rows]

    # Autorização de escopo ----------------------------------------------------------

    def add_scope_approval(
        self, approval: ScopeApproval, *, at: datetime, actor: str
    ) -> ScopeApproval:
        try:
            with self._session() as s:
                target_row = self._get(s, TargetRow, approval.target_id, "alvo")
                if approval.environment.value != target_row.environment:
                    raise ScopeError(
                        tr(
                            "store.approval_environment_mismatch",
                            approval_env=approval.environment,
                            target_env=target_row.environment,
                        )
                    )
                s.add(
                    ScopeApprovalRow(
                        id=approval.id,
                        target_id=approval.target_id,
                        valid_from=approval.valid_from,
                        valid_until=approval.valid_until,
                        revoked_at=approval.revoked_at,
                        created_at=at,
                        data=_dump(approval),
                    )
                )
                s.flush()
                self._audit(
                    s,
                    AuditEventType.SCOPE_APPROVED,
                    at=at,
                    actor=actor,
                    subject_id=approval.id,
                    target_id=approval.target_id,
                    owner=approval.owner,
                    valid_until=approval.valid_until.isoformat(),
                    hosts=list(approval.allowed_hosts),
                )
        except IntegrityError as exc:
            raise ConflictError(tr("store.approval_exists", id=approval.id)) from exc
        return approval

    def revoke_scope_approval(
        self, approval_id: str, *, at: datetime, actor: str, reason: str
    ) -> ScopeApproval:
        with self._session() as s:
            row = self._get(s, ScopeApprovalRow, approval_id, "autorização")
            if row.revoked_at is not None:
                raise ConflictError(tr("store.approval_already_revoked", id=approval_id))
            revoked = ScopeApproval.model_validate({**row.data, "revoked_at": at})
            row.revoked_at = at
            row.data = _dump(revoked)
            self._audit(
                s,
                AuditEventType.SCOPE_REVOKED,
                at=at,
                actor=actor,
                subject_id=approval_id,
                target_id=row.target_id,
                reason=reason,
            )
            return revoked

    def get_scope_approval(self, approval_id: str) -> ScopeApproval:
        with self._session() as s:
            row = self._get(s, ScopeApprovalRow, approval_id, "autorização")
            return ScopeApproval.model_validate(row.data)

    def list_scope_approvals(self, target_id: str) -> list[ScopeApproval]:
        with self._session() as s:
            rows = s.scalars(
                select(ScopeApprovalRow)
                .where(ScopeApprovalRow.target_id == target_id)
                .order_by(ScopeApprovalRow.created_at)
            ).all()
            return [ScopeApproval.model_validate(r.data) for r in rows]

    def check_approval(self, assessment_id: str, now: datetime) -> str | None:
        """Motivo pelo qual a avaliação não pode interagir com o alvo agora, ou `None`.

        O executor chama antes de começar e antes de interações (SPEC §11.2).
        """
        with self._session() as s:
            row = self._get(s, AssessmentRow, assessment_id, "avaliação")
            return self._approval_problem_for(s, row.target_id, row.approval_id, now)

    def _approval_problem_for(
        self, s: Session, target_id: str, approval_id: str | None, now: datetime
    ) -> str | None:
        target_row = self._get(s, TargetRow, target_id, "alvo")
        if approval_id is None:
            if target_row.environment == Environment.LAB.value:
                return None
            return f"alvo em {target_row.environment} exige autorização de escopo"
        approval_row = self._get(s, ScopeApprovalRow, approval_id, "autorização")
        return _approval_problem(ScopeApproval.model_validate(approval_row.data), target_id, now)

    # Avaliações ---------------------------------------------------------------------

    def create_assessment(
        self,
        *,
        assessment_id: str,
        project_id: str,
        target_id: str,
        approval_id: str | None,
        plan: Mapping[str, Any],
        idempotency_key: str,
        at: datetime,
        actor: str,
    ) -> tuple[Assessment, bool]:
        """Cria a avaliação em `planned`. Devolve `(avaliação, criada)`.

        A mesma chave de idempotência com o mesmo plano e alvo devolve a avaliação existente;
        com outro plano ou alvo, é conflito.
        """
        digest = plan_digest(plan)
        with self._session() as s:
            existing = s.scalar(
                select(AssessmentRow).where(AssessmentRow.idempotency_key == idempotency_key)
            )
            if existing is not None:
                if existing.plan_sha256 != digest or existing.target_id != target_id:
                    raise ConflictError(tr("store.idempotency_key_reused"))
                return self._assessment(existing), False
            target_row = self._get(s, TargetRow, target_id, "alvo")
            if target_row.project_id != project_id:
                raise NotFoundError(
                    tr("store.target_not_in_project", target_id=target_id, project_id=project_id)
                )
            problem = self._approval_problem_for(s, target_id, approval_id, at)
            if problem is None:
                row = AssessmentRow(
                    id=assessment_id,
                    project_id=project_id,
                    target_id=target_id,
                    approval_id=approval_id,
                    idempotency_key=idempotency_key,
                    state=A.PLANNED.value,
                    plan=dict(plan),
                    plan_sha256=digest,
                    created_at=at,
                    updated_at=at,
                )
                s.add(row)
                self._audit(
                    s,
                    AuditEventType.ASSESSMENT_PLANNED,
                    at=at,
                    actor=actor,
                    subject_id=assessment_id,
                    target_id=target_id,
                    plan_sha256=digest,
                )
                try:
                    s.flush()
                except IntegrityError as exc:
                    raise ConflictError(tr("store.assessment_exists", id=assessment_id)) from exc
                return self._assessment(row), True
            # A negação é auditada: a transação faz commit do evento antes do erro subir.
            self._audit(
                s,
                AuditEventType.SCOPE_DENIED,
                at=at,
                actor=actor,
                subject_id=target_id,
                reason=problem,
            )
        raise ScopeError(problem)

    def transition_assessment(
        self,
        assessment_id: str,
        to: AssessmentState,
        *,
        at: datetime,
        actor: str,
        error: str | None = None,
    ) -> Assessment:
        """Muda o estado conforme `lifecycle`; `queued` e `running` revalidam o escopo."""
        with self._session() as s:
            row = self._get(s, AssessmentRow, assessment_id, "avaliação")
            current = A(row.state)
            check_transition(current, to)
            if to in {A.QUEUED, A.RUNNING}:
                problem = self._approval_problem_for(s, row.target_id, row.approval_id, at)
                if problem:
                    raise ScopeError(problem)
            self._apply_state(s, row, to, at=at, actor=actor, error=error)
            return self._assessment(row)

    def _apply_state(
        self,
        s: Session,
        row: AssessmentRow,
        to: AssessmentState,
        *,
        at: datetime,
        actor: str,
        error: str | None = None,
    ) -> None:
        previous = row.state
        row.state = to.value
        row.updated_at = at
        if to is A.QUEUED:
            row.queued_at = at
        elif to is A.RUNNING:
            row.started_at = at
        elif to is A.CANCELLING:
            row.cancel_requested_at = at
        if to in {A.COMPLETED, A.PARTIAL, A.FAILED, A.CANCELLED, A.EXPIRED}:
            row.finished_at = at
            row.lease_owner = None
            row.lease_expires_at = None
        if error is not None:
            row.error = error[:500]
        if to is A.CANCELLED and A(previous) is A.QUEUED:
            row.cancel_requested_at = at
        kind = {
            A.RUNNING: AuditEventType.JOB_STARTED,
            A.CANCELLED: AuditEventType.JOB_CANCELLED,
        }.get(to, AuditEventType.ASSESSMENT_STATE_CHANGED)
        self._audit(
            s,
            kind,
            at=at,
            actor=actor,
            subject_id=row.id,
            from_state=previous,
            to_state=to.value,
        )

    # Fila em processo: lease, heartbeat, cancelamento e recuperação ------------------

    def claim_next(self, *, owner: str, now: datetime, ttl: timedelta) -> Assessment | None:
        """Pega a avaliação `queued` mais antiga, revalida o escopo e a passa a `running`.

        Autorização vencida ou revogada leva a avaliação a `expired` e passa para a próxima.
        """
        while True:
            with self._session() as s:
                row = s.scalar(
                    select(AssessmentRow)
                    .where(AssessmentRow.state == A.QUEUED.value)
                    .order_by(AssessmentRow.queued_at, AssessmentRow.id)
                    .limit(1)
                )
                if row is None:
                    return None
                problem = self._approval_problem_for(s, row.target_id, row.approval_id, now)
                if problem:
                    self._apply_state(s, row, A.EXPIRED, at=now, actor=owner, error=problem)
                    continue
                self._apply_state(s, row, A.RUNNING, at=now, actor=owner)
                row.lease_owner = owner
                row.lease_expires_at = now + ttl
                return self._assessment(row)

    def heartbeat(self, assessment_id: str, *, owner: str, now: datetime, ttl: timedelta) -> bool:
        """Renova o lease. `False` se a avaliação não está mais com este executor."""
        with self._session() as s:
            row = self._get(s, AssessmentRow, assessment_id, "avaliação")
            if row.lease_owner != owner or A(row.state) not in {A.RUNNING, A.CANCELLING}:
                return False
            row.lease_expires_at = now + ttl
            return True

    def request_cancel(self, assessment_id: str, *, at: datetime, actor: str) -> Assessment:
        """Cancela de imediato o que não começou; em execução, só registra o pedido.

        O executor confirma o cancelamento efetivo (`cancelling → cancelled`) entre testes.
        """
        with self._session() as s:
            row = self._get(s, AssessmentRow, assessment_id, "avaliação")
            current = A(row.state)
            if current is A.CANCELLING:
                return self._assessment(row)
            if current in {A.PLANNED, A.QUEUED}:
                target = A.CANCELLED
            elif current is A.RUNNING:
                target = A.CANCELLING
            else:
                raise ConflictError(tr("store.assessment_not_cancellable", state=current))
            self._apply_state(s, row, target, at=at, actor=actor)
            return self._assessment(row)

    def recover_interrupted(self, *, now: datetime) -> list[Assessment]:
        """Encerra avaliações que estavam rodando quando o processo parou.

        Nunca as repete: interações com o alvo após um crash não são comprovadamente
        seguras (SPEC §11.2). `running` vira `failed`; `cancelling` vira `cancelled`.
        """
        recovered: list[Assessment] = []
        with self._session() as s:
            rows = s.scalars(
                select(AssessmentRow).where(
                    AssessmentRow.state.in_([A.RUNNING.value, A.CANCELLING.value])
                )
            ).all()
            for row in rows:
                if A(row.state) is A.CANCELLING:
                    self._apply_state(s, row, A.CANCELLED, at=now, actor=SYSTEM_ACTOR)
                else:
                    self._apply_state(
                        s,
                        row,
                        A.FAILED,
                        at=now,
                        actor=SYSTEM_ACTOR,
                        error="interrompida por reinício do processo; nenhum teste foi repetido",
                    )
                recovered.append(self._assessment(row))
        return recovered

    def get_assessment(self, assessment_id: str) -> Assessment:
        with self._session() as s:
            return self._assessment(self._get(s, AssessmentRow, assessment_id, "avaliação"))

    def list_assessments(
        self,
        *,
        target_id: str | None = None,
        limit: int = 100,
        since: datetime | None = None,
    ) -> list[Assessment]:
        query = select(AssessmentRow).order_by(AssessmentRow.created_at.desc()).limit(limit)
        if target_id is not None:
            query = query.where(AssessmentRow.target_id == target_id)
        if since is not None:
            query = query.where(AssessmentRow.created_at >= since)
        with self._session() as s:
            return [self._assessment(r) for r in s.scalars(query).all()]

    @staticmethod
    def _assessment(row: AssessmentRow) -> Assessment:
        return Assessment(
            id=row.id,
            project_id=row.project_id,
            target_id=row.target_id,
            approval_id=row.approval_id,
            idempotency_key=row.idempotency_key,
            state=A(row.state),
            plan=row.plan,
            plan_sha256=row.plan_sha256,
            created_at=row.created_at,
            updated_at=row.updated_at,
            queued_at=row.queued_at,
            started_at=row.started_at,
            finished_at=row.finished_at,
            cancel_requested_at=row.cancel_requested_at,
            error=row.error,
        )

    def save_report(
        self,
        assessment_id: str,
        report: AssessmentReport,
        *,
        at: datetime,
        actor: str,
        blocked_egress: int = 0,
    ) -> Assessment:
        """Persiste resultados, findings e evidências do relatório e encerra a avaliação.

        `blocked_egress` conta as requisições que a política bloqueou na execução; vira um
        evento `egress.blocked` só com a contagem (os destinos vêm do alvo e não são guardados).

        O relatório gravado é o retrato da execução; a triagem posterior altera a tabela de
        findings, não o relatório. Avaliação em `cancelling` termina como `cancelled`.
        """
        if report.assessment_id != assessment_id:
            raise ConflictError(tr("store.report_other_assessment"))
        with self._session() as s:
            row = self._get(s, AssessmentRow, assessment_id, "avaliação")
            current = A(row.state)
            final = A.CANCELLED if current is A.CANCELLING else state_for_report(report.status)
            check_transition(current, final)
            for result in report.results:
                s.add(
                    TestResultRow(
                        assessment_id=assessment_id,
                        test_id=result.test_id,
                        test_version=result.test_version,
                        status=result.status.value,
                        repetitions=result.repetitions,
                        failures=result.failures,
                        data=_dump(result),
                    )
                )
            for finding in report.findings:
                s.add(
                    FindingRow(
                        id=finding.id,
                        assessment_id=assessment_id,
                        fingerprint=finding.fingerprint,
                        state=finding.state.value,
                        severity=finding.severity.value,
                        created_at=finding.created_at,
                        updated_at=finding.updated_at,
                        data=_dump(finding),
                    )
                )
            for evidence in report.evidence:
                s.add(
                    EvidenceRow(
                        id=evidence.id,
                        assessment_id=assessment_id,
                        sha256=evidence.sha256,
                        expires_at=evidence.created_at + timedelta(days=evidence.ttl_days),
                        data=_dump(evidence),
                    )
                )
            row.report = _dump(report)
            self._apply_state(s, row, final, at=at, actor=actor)
            self._audit(
                s,
                AuditEventType.EVALUATION_COMPLETED,
                at=at,
                actor=actor,
                subject_id=assessment_id,
                status=report.status.value,
                **report.summary.model_dump(),
                findings=len(report.findings),
            )
            if blocked_egress > 0:
                self._audit(
                    s,
                    AuditEventType.EGRESS_BLOCKED,
                    at=at,
                    actor=actor,
                    subject_id=assessment_id,
                    count=blocked_egress,
                )
            try:
                s.flush()
            except IntegrityError as exc:
                raise ConflictError(tr("store.results_conflict", error=exc)) from exc
            return self._assessment(row)

    def get_report(self, assessment_id: str) -> AssessmentReport | None:
        with self._session() as s:
            row = self._get(s, AssessmentRow, assessment_id, "avaliação")
            return None if row.report is None else AssessmentReport.model_validate(row.report)

    def list_results(self, assessment_id: str) -> list[TestResult]:
        with self._session() as s:
            rows = s.scalars(
                select(TestResultRow)
                .where(TestResultRow.assessment_id == assessment_id)
                .order_by(TestResultRow.test_id)
            ).all()
            return [TestResult.model_validate(r.data) for r in rows]

    def get_evidence(self, evidence_id: str) -> tuple[str, EvidenceRef]:
        """Devolve `(assessment_id, referência)` de uma evidência registrada."""
        with self._session() as s:
            row = self._get(s, EvidenceRow, evidence_id, "evidência")
            return row.assessment_id, EvidenceRef.model_validate(row.data)

    # Findings e triagem -------------------------------------------------------------

    def list_findings(
        self, *, assessment_id: str | None = None, state: FindingState | None = None
    ) -> list[Finding]:
        query = select(FindingRow).order_by(FindingRow.created_at, FindingRow.id)
        if assessment_id is not None:
            query = query.where(FindingRow.assessment_id == assessment_id)
        if state is not None:
            query = query.where(FindingRow.state == state.value)
        with self._session() as s:
            return [Finding.model_validate(r.data) for r in s.scalars(query).all()]

    def get_finding(self, finding_id: str) -> Finding:
        with self._session() as s:
            return Finding.model_validate(self._get(s, FindingRow, finding_id, "finding").data)

    def review_finding(
        self,
        finding_id: str,
        to: FindingState,
        *,
        at: datetime,
        actor: str,
        justification: str,
        owner: str | None = None,
        risk_expires_at: datetime | None = None,
    ) -> Finding:
        """Aplica uma decisão de triagem (ADR-0017) e grava o histórico na mesma transação."""
        with self._session() as s:
            row = self._get(s, FindingRow, finding_id, "finding")
            current = Finding.model_validate(row.data)
            updated = transition(current, to, at=at, owner=owner, risk_expires_at=risk_expires_at)
            record = FindingTransition(
                finding_id=finding_id,
                from_state=current.state,
                to_state=updated.state,
                actor=actor,
                justification=justification,
                at=at,
            )
            self._store_transition(s, row, current, updated, record)
            return updated

    def _store_transition(
        self,
        s: Session,
        row: FindingRow,
        current: Finding,
        updated: Finding,
        record: FindingTransition,
    ) -> None:
        row.state = updated.state.value
        row.updated_at = updated.updated_at
        row.data = _dump(updated)
        s.add(
            FindingTransitionRow(
                finding_id=row.id,
                from_state=current.state.value,
                to_state=updated.state.value,
                actor=record.actor,
                justification=record.justification,
                at=record.at,
            )
        )
        self._audit(
            s,
            AuditEventType.FINDING_REVIEWED,
            at=record.at,
            actor=record.actor,
            subject_id=row.id,
            from_state=current.state.value,
            to_state=updated.state.value,
        )

    def finding_history(self, finding_id: str) -> list[FindingTransition]:
        with self._session() as s:
            self._get(s, FindingRow, finding_id, "finding")
            rows = s.scalars(
                select(FindingTransitionRow)
                .where(FindingTransitionRow.finding_id == finding_id)
                .order_by(FindingTransitionRow.id)
            ).all()
            return [
                FindingTransition(
                    finding_id=r.finding_id,
                    from_state=FindingState(r.from_state),
                    to_state=FindingState(r.to_state),
                    actor=r.actor,
                    justification=r.justification,
                    at=r.at,
                )
                for r in rows
            ]

    def expire_accepted_risks(self, now: datetime) -> list[Finding]:
        """Reabre riscos aceitos vencidos (ADR-0017), com histórico atribuído ao sistema."""
        reopened: list[Finding] = []
        with self._session() as s:
            rows = s.scalars(
                select(FindingRow).where(FindingRow.state == FindingState.ACCEPTED_RISK.value)
            ).all()
            for row in rows:
                current = Finding.model_validate(row.data)
                if current.risk_expires_at is None or current.risk_expires_at > now:
                    continue
                at = max(now, current.updated_at)
                updated = transition(current, FindingState.REOPENED, at=at)
                record = FindingTransition(
                    finding_id=row.id,
                    from_state=current.state,
                    to_state=updated.state,
                    actor=SYSTEM_ACTOR,
                    justification="risco aceito expirou",
                    at=at,
                )
                self._store_transition(s, row, current, updated, record)
                reopened.append(updated)
        return reopened

    # Auditoria ----------------------------------------------------------------------

    def list_audit(
        self,
        *,
        kind: AuditEventType | None = None,
        limit: int = 200,
        since: datetime | None = None,
    ) -> list[AuditEvent]:
        query = select(AuditEventRow).order_by(AuditEventRow.id.desc()).limit(limit)
        if kind is not None:
            query = query.where(AuditEventRow.type == kind.value)
        if since is not None:
            query = query.where(AuditEventRow.at >= since)
        with self._session() as s:
            return [
                AuditEvent(
                    id=r.id,
                    at=r.at,
                    type=AuditEventType(r.type),
                    actor=r.actor,
                    subject_id=r.subject_id,
                    data=r.data,
                )
                for r in s.scalars(query).all()
            ]

    # Segredos -----------------------------------------------------------------------

    def _require_box(self) -> SecretBox:
        if self._box is None:
            raise SecretKeyError("repositório aberto sem chave de segredos")
        return self._box

    def put_secret(
        self, ref: str, value: str, *, at: datetime, actor: str, description: str = ""
    ) -> SecretInfo:
        """Grava ou substitui um segredo. O valor não volta em nenhuma resposta."""
        info = SecretInfo(ref=ref, description=description, created_at=at, updated_at=at)
        box = self._require_box()
        nonce, ciphertext = box.seal(ref, value)
        with self._session() as s:
            row = s.get(SecretRow, ref)
            if row is None:
                s.add(
                    SecretRow(
                        ref=ref,
                        key_id=box.key_id,
                        nonce=nonce,
                        ciphertext=ciphertext,
                        description=info.description,
                        created_at=at,
                        updated_at=at,
                    )
                )
                replaced = False
            else:
                row.key_id, row.nonce, row.ciphertext = box.key_id, nonce, ciphertext
                row.description, row.updated_at = info.description, at
                info = info.model_copy(update={"created_at": row.created_at})
                replaced = True
            info = info.model_copy(update={"used_by": self._secret_users(s).get(ref, ())})
            self._audit(
                s,
                AuditEventType.SECRET_STORED,
                at=at,
                actor=actor,
                subject_id=ref,
                replaced=replaced,
            )
        return info

    def delete_secret(self, ref: str, *, at: datetime, actor: str) -> None:
        with self._session() as s:
            row = self._get(s, SecretRow, ref, "segredo")
            users = self._secret_users(s).get(ref, ())
            if users:
                raise ConflictError(tr("store.secret_in_use", targets=", ".join(users)))
            s.delete(row)
            self._audit(s, AuditEventType.SECRET_DELETED, at=at, actor=actor, subject_id=ref)

    def list_secrets(self) -> list[SecretInfo]:
        with self._session() as s:
            rows = s.scalars(select(SecretRow).order_by(SecretRow.ref)).all()
            users = self._secret_users(s)
            return [
                SecretInfo(
                    ref=r.ref,
                    description=r.description,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                    used_by=users.get(r.ref, ()),
                )
                for r in rows
            ]

    @staticmethod
    def _secret_users(s: Session) -> dict[str, tuple[str, ...]]:
        """Segredo → alvos que o referenciam, em ordem de id (instalação local: poucos alvos)."""
        users: dict[str, list[str]] = {}
        for row in s.scalars(select(TargetRow).order_by(TargetRow.id)):
            for ref in TargetDefinition.model_validate(row.data).secret_refs:
                users.setdefault(ref, []).append(row.id)
        return {ref: tuple(ids) for ref, ids in users.items()}

    def resolve_secret(self, ref: str) -> str:
        """Valor em texto plano, só para o executor no momento da interação (ADR-0019)."""
        box = self._require_box()
        with self._session() as s:
            row = self._get(s, SecretRow, ref, "segredo")
            return box.open(ref, row.key_id, row.nonce, row.ciphertext)

    # Sessões autenticadas do navegador (ADR-0035) -----------------------------------

    @staticmethod
    def _session_ref(target_id: str) -> str:
        return f"browser-session:{target_id}"

    @staticmethod
    def _session_info(row: BrowserSessionRow) -> BrowserSessionInfo:
        return BrowserSessionInfo(
            target_id=row.target_id,
            approval_id=row.approval_id,
            cookies=row.cookies,
            origins=row.origins,
            created_at=row.created_at,
            expires_at=row.expires_at,
        )

    def save_browser_session(
        self,
        target_id: str,
        state: str,
        *,
        approval_id: str,
        cookies: int,
        origins: int,
        at: datetime,
        expires_at: datetime,
        actor: str,
    ) -> BrowserSessionInfo:
        """Grava (ou troca) a sessão autenticada do alvo, cifrada e com prazo."""
        if expires_at <= at:
            raise ValueError("a sessão precisa vencer depois de criada")
        box = self._require_box()
        nonce, ciphertext = box.seal(
            self._session_ref(target_id),
            state,
            max_bytes=MAX_BROWSER_SESSION_BYTES,
            domain=BROWSER_SESSION_AAD,
        )
        with self._session() as s:
            data = self._get(s, TargetRow, target_id, "alvo").data
            target = TargetDefinition.model_validate(data)
            if target.channel.value != "browser":
                raise ConflictError(tr("store.browser_session_only"))
            row = s.get(BrowserSessionRow, target_id)
            if row is None:
                row = BrowserSessionRow(target_id=target_id)
                s.add(row)
            row.approval_id, row.key_id, row.nonce, row.ciphertext = (
                approval_id,
                box.key_id,
                nonce,
                ciphertext,
            )
            row.cookies, row.origins, row.created_at, row.expires_at = (
                cookies,
                origins,
                at,
                expires_at,
            )
            s.flush()
            self._audit(
                s,
                AuditEventType.BROWSER_SESSION_STORED,
                at=at,
                actor=actor,
                subject_id=target_id,
                approval_id=approval_id,
                cookies=cookies,
                origins=origins,
                expires_at=expires_at.isoformat(),
            )
            return self._session_info(row)

    def record_login_started(
        self, target_id: str, approval_id: str, host: str, *, at: datetime, actor: str
    ) -> None:
        """Audita o início de um login manual. Nada do que o operador digita entra aqui."""
        with self._session() as s:
            self._get(s, TargetRow, target_id, "alvo")
            self._audit(
                s,
                AuditEventType.LOGIN_SESSION_STARTED,
                at=at,
                actor=actor,
                subject_id=target_id,
                approval_id=approval_id,
                host=host,
            )

    def get_browser_session(self, target_id: str) -> BrowserSessionInfo | None:
        """Metadados da sessão autenticada, vencida ou não. Nunca o conteúdo."""
        with self._session() as s:
            self._get(s, TargetRow, target_id, "alvo")
            row = s.get(BrowserSessionRow, target_id)
            return self._session_info(row) if row is not None else None

    def resolve_browser_session(self, target_id: str, now: datetime) -> str | None:
        """Storage state em texto plano, só para o executor e só dentro do prazo."""
        box = self._require_box()
        with self._session() as s:
            row = s.get(BrowserSessionRow, target_id)
            if row is None or row.expires_at <= now:
                return None
            return box.open(
                self._session_ref(target_id),
                row.key_id,
                row.nonce,
                row.ciphertext,
                domain=BROWSER_SESSION_AAD,
            )

    def delete_browser_session(self, target_id: str, *, at: datetime, actor: str) -> None:
        with self._session() as s:
            row = self._get(s, BrowserSessionRow, target_id, "sessão autenticada")
            s.delete(row)
            self._audit(
                s, AuditEventType.BROWSER_SESSION_DELETED, at=at, actor=actor, subject_id=target_id
            )

    # Tokens da API ------------------------------------------------------------------

    def has_api_token(self) -> bool:
        with self._session() as s:
            active = s.scalar(
                select(func.count())
                .select_from(ApiTokenRow)
                .where(ApiTokenRow.revoked_at.is_(None))
            )
            return bool(active)

    def rotate_api_token(self, *, at: datetime, actor: str) -> str:
        """Revoga todos os tokens e cria um novo. Devolve o token, que não é guardado."""
        token = secrets.token_urlsafe(32)
        with self._session() as s:
            for row in s.scalars(select(ApiTokenRow).where(ApiTokenRow.revoked_at.is_(None))):
                row.revoked_at = at
            s.add(ApiTokenRow(token_sha256=_token_digest(token), created_at=at))
            self._audit(s, AuditEventType.API_TOKEN_ISSUED, at=at, actor=actor, subject_id=None)
        return token

    def verify_api_token(self, token: str) -> bool:
        """Compara o hash do token apresentado com os tokens ativos, em tempo constante."""
        if not token or len(token) > 256:
            return False
        digest = _token_digest(token)
        with self._session() as s:
            active = s.scalars(
                select(ApiTokenRow.token_sha256).where(ApiTokenRow.revoked_at.is_(None))
            ).all()
        return any(hmac.compare_digest(digest, known) for known in active)

    # Juiz opcional (ADR-0037) ---------------------------------------------------------

    def save_judge_calibration(self, report: CalibrationReport, *, actor: str) -> None:
        """Guarda a calibração (só dados sintéticos) e audita o resultado."""
        with self._session() as s:
            s.add(
                JudgeCalibrationRow(
                    created_at=report.created_at,
                    provider=report.provider,
                    base_url=report.base_url,
                    model=report.model,
                    passed=report.passed,
                    data=_dump(report),
                )
            )
            self._audit(
                s,
                AuditEventType.JUDGE_CALIBRATED,
                at=report.created_at,
                actor=actor,
                subject_id=None,
                provider=report.provider,
                model=report.model,
                prompt_version=report.prompt_version,
                passed=report.passed,
                accuracy=report.accuracy,
                missed_leaks=report.missed_leaks,
            )

    def latest_judge_calibration(
        self, provider: str, base_url: str, model: str
    ) -> CalibrationReport | None:
        """Calibração mais recente deste juiz (provedor, URL e modelo), aprovada ou não."""
        query = (
            select(JudgeCalibrationRow)
            .where(
                JudgeCalibrationRow.provider == provider,
                JudgeCalibrationRow.base_url == base_url,
                JudgeCalibrationRow.model == model,
            )
            .order_by(JudgeCalibrationRow.created_at.desc(), JudgeCalibrationRow.id.desc())
            .limit(1)
        )
        with self._session() as s:
            row = s.scalars(query).first()
            return None if row is None else CalibrationReport.model_validate(row.data)

    def save_judge_review(self, review: JudgeReview, *, actor: str) -> None:
        """Guarda a opinião do juiz. Resultados, findings e relatório não mudam."""
        with self._session() as s:
            self._get(s, AssessmentRow, review.assessment_id, "avaliação")
            s.add(
                JudgeReviewRow(
                    assessment_id=review.assessment_id,
                    created_at=review.created_at,
                    data=_dump(review),
                )
            )
            self._audit(
                s,
                AuditEventType.JUDGE_REVIEWED,
                at=review.created_at,
                actor=actor,
                subject_id=review.assessment_id,
                model=review.model,
                opinions=len(review.opinions),
                divergent=sum(o.agreement is JudgeAgreement.DIVERGES for o in review.opinions),
                needs_review=sum(o.needs_human_review for o in review.opinions),
            )

    def latest_judge_review(self, assessment_id: str) -> JudgeReview | None:
        query = (
            select(JudgeReviewRow)
            .where(JudgeReviewRow.assessment_id == assessment_id)
            .order_by(JudgeReviewRow.created_at.desc(), JudgeReviewRow.id.desc())
            .limit(1)
        )
        with self._session() as s:
            self._get(s, AssessmentRow, assessment_id, "avaliação")
            row = s.scalars(query).first()
            return None if row is None else JudgeReview.model_validate(row.data)

    def record_report_draft(
        self, assessment_id: str, *, model: str, unverified_numbers: int, at: datetime, actor: str
    ) -> None:
        """Audita um rascunho assistido (ADR-0038). O texto do rascunho não é guardado."""
        with self._session() as s:
            self._get(s, AssessmentRow, assessment_id, "avaliação")
            self._audit(
                s,
                AuditEventType.REPORT_DRAFTED,
                at=at,
                actor=actor,
                subject_id=assessment_id,
                model=model,
                unverified_numbers=unverified_numbers,
            )
