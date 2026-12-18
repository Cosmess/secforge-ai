"""Fila em processo (ADR-0004, ADR-0021).

Um executor por processo, uma avaliação por vez. A execução roda numa thread própria (o
Promptfoo e o laboratório em processo são síncronos), sem travar o event loop da API.

- Ao iniciar, encerra o que ficou em `running`/`cancelling` de um processo anterior, sem
  repetir interações com o alvo.
- O lease é renovado a cada teste; o cancelamento é cooperativo, verificado entre testes
  (`checkpoint`), e só então a avaliação passa de `cancelling` a `cancelled`.
- Falha inesperada vira `failed` com mensagem genérica; o detalhe vai só para o log.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import TypeAdapter

from secforge.adapters.base import BrowserSandboxError
from secforge.api.progress import ProgressBus
from secforge.api.schemas import AssessmentEvent, AssessmentPlan, LabPlan, TargetPlan
from secforge.assessment.lifecycle import FINAL_STATES
from secforge.assessment.run import RunOutput
from secforge.assessment.target_runner import TargetRunError, run_target
from secforge.catalog import Catalog
from secforge.domain import AssessmentState, Channel, TestStatus
from secforge.domain.recorder import profile_digest
from secforge.evidence import write_evidence
from secforge.lab.runner import LabChannel, RunCancelledError, run_lab
from secforge.scope import PolicyEngine
from secforge.store import Assessment, Store

A = AssessmentState
LOG = logging.getLogger("secforge.worker")
LEASE_TTL = timedelta(minutes=2)
POLL_SECONDS = 5.0
_PLAN: TypeAdapter[LabPlan | TargetPlan] = TypeAdapter(AssessmentPlan)


SESSION_EXPIRED = (
    "a sessão autenticada do alvo venceu ou foi removida depois da aprovação do plano; "
    "faça o login manual de novo e revise o plano"
)


class ProfileChangedError(RuntimeError):
    """O perfil de browser do alvo mudou depois que o plano foi aprovado."""


def _now() -> datetime:
    return datetime.now(UTC)


class AssessmentWorker:
    def __init__(
        self,
        store: Store,
        catalog: Catalog,
        evidence_dir: Path,
        bus: ProgressBus,
        *,
        promptfoo_bin: str | None = None,
        browser_sandbox: bool = True,
        clock: Callable[[], datetime] = _now,
        engine: PolicyEngine | None = None,
    ) -> None:
        self.store = store
        self.catalog = catalog
        self.evidence_dir = evidence_dir
        self.bus = bus
        self.owner = f"worker-{secrets.token_hex(4)}"
        self._promptfoo_bin = promptfoo_bin
        self._browser_sandbox = browser_sandbox
        self._clock = clock
        self._engine = engine if engine is not None else PolicyEngine(clock=clock)
        self._wake = asyncio.Event()

    def wake(self) -> None:
        self._wake.set()

    def publish_state(self, assessment: Assessment, actor: str | None = None) -> None:
        event = AssessmentEvent(
            type="state", assessment_id=assessment.id, state=assessment.state, actor=actor
        )
        self.bus.publish(assessment.id, event.model_dump(mode="json", exclude_none=True))

    def recover(self) -> list[Assessment]:
        recovered = self.store.recover_interrupted(now=self._clock())
        for assessment in recovered:
            LOG.warning("avaliação %s encerrada após reinício: %s", assessment.id, assessment.state)
            self.publish_state(assessment, "system")
        return recovered

    async def run_forever(self) -> None:
        self.recover()
        while True:
            processed = await self.run_once()
            if not processed:
                self._wake.clear()
                with suppress(TimeoutError):
                    await asyncio.wait_for(self._wake.wait(), timeout=POLL_SECONDS)

    async def run_once(self) -> bool:
        """Executa a próxima avaliação da fila. `False` se a fila estava vazia."""
        assessment = self.store.claim_next(owner=self.owner, now=self._clock(), ttl=LEASE_TTL)
        if assessment is None:
            return False
        self.publish_state(assessment, self.owner)
        await asyncio.to_thread(self._execute, assessment)
        return True

    def _checkpoint(self, assessment_id: str) -> Callable[[str, TestStatus | None], None]:
        def checkpoint(test_id: str, status: TestStatus | None) -> None:
            event = AssessmentEvent(
                type="test.started" if status is None else "test.finished",
                assessment_id=assessment_id,
                test_id=test_id,
                status=status,
            )
            self.bus.publish(assessment_id, event.model_dump(mode="json", exclude_none=True))
            alive = self.store.heartbeat(
                assessment_id, owner=self.owner, now=self._clock(), ttl=LEASE_TTL
            )
            current = self.store.get_assessment(assessment_id).state
            if not alive or current is A.CANCELLING:
                raise RunCancelledError(assessment_id)
            problem = self.store.check_approval(assessment_id, self._clock())
            if problem:  # autorização revogada ou vencida no meio da execução
                self.store.request_cancel(assessment_id, at=self._clock(), actor="policy")
                raise RunCancelledError(problem)

        return checkpoint

    def _run(self, assessment: Assessment) -> RunOutput:
        aid = assessment.id
        plan = _PLAN.validate_python(assessment.plan)
        if isinstance(plan, LabPlan):
            profile = None
            if plan.channel is LabChannel.BROWSER:
                profile = self.store.get_target(assessment.target_id).browser_profile
                current = profile_digest(profile) if profile else None
                if current != plan.browser_profile_sha256:
                    raise ProfileChangedError(aid)
            lab = run_lab(
                self.catalog,
                plan.mode,
                aid.removeprefix("lab-"),
                now=self._clock(),
                channel=plan.channel,
                not_applicable=plan.not_applicable,
                promptfoo_bin=self._promptfoo_bin,
                browser_sandbox=self._browser_sandbox,
                checkpoint=self._checkpoint(aid),
                browser_profile=profile,
            )
            return RunOutput(
                report=lab.report,
                evidence_text=lab.evidence_text,
                blocked_egress=list(lab.blocked_egress),
            )
        if assessment.approval_id is None:  # o repositório já impede; defesa em profundidade
            raise RuntimeError("avaliação de alvo real sem autorização")
        target = self.store.get_target(assessment.target_id)
        if target.channel is Channel.BROWSER:
            current = profile_digest(target.browser_profile) if target.browser_profile else None
            if current is None or current != plan.browser_profile_sha256:
                raise ProfileChangedError(aid)
        session = None
        if plan.browser_session:
            session = self.store.resolve_browser_session(target.id, self._clock())
            if session is None:
                raise TargetRunError(SESSION_EXPIRED)
        if target.mcp_profile is not None:
            from secforge.assessment.mcp_runner import McpRunSpec, run_mcp  # noqa: PLC0415

            return run_mcp(
                self.catalog,
                target.mcp_profile,
                self.store.get_scope_approval(assessment.approval_id),
                self._engine,
                McpRunSpec(
                    assessment_id=aid,
                    run_id=aid.removeprefix("asm-"),
                    target_id=target.id,
                    environment=target.environment,
                ),
                resolve_secret=self.store.resolve_secret,
                not_applicable=plan.not_applicable,
                checkpoint=self._checkpoint(aid),
                started=self._clock(),
            )
        return run_target(
            self.catalog,
            target,
            self.store.get_scope_approval(assessment.approval_id),
            self._engine,
            assessment_id=aid,
            run_id=aid.removeprefix("asm-"),
            resolve_secret=self.store.resolve_secret,
            not_applicable=plan.not_applicable,
            checkpoint=self._checkpoint(aid),
            started=self._clock(),
            browser_session=session,
        )

    def _execute(self, assessment: Assessment) -> None:
        aid = assessment.id
        try:
            run = self._run(assessment)
            base = self.evidence_dir / aid
            for ref in run.report.evidence:
                write_evidence(base, ref.uri, run.evidence_text[ref.id])
            final = self.store.save_report(
                aid,
                run.report,
                at=self._clock(),
                actor=self.owner,
                blocked_egress=len(run.blocked_egress),
            )
        except ProfileChangedError:
            final = self.store.transition_assessment(
                aid,
                A.FAILED,
                at=self._clock(),
                actor=self.owner,
                error="o perfil de browser do alvo mudou depois da aprovação do plano; "
                "revise o plano de novo",
            )
        except (BrowserSandboxError, TargetRunError) as exc:
            # Texto fixo do SecForge (sandbox, sidecar, perfil ou canary), sem dado do alvo.
            final = self.store.transition_assessment(
                aid, A.FAILED, at=self._clock(), actor=self.owner, error=str(exc)[:500]
            )
        except RunCancelledError:
            current = self.store.get_assessment(aid)
            if current.state in FINAL_STATES:
                final = current
            else:
                final = self.store.transition_assessment(
                    aid, A.CANCELLED, at=self._clock(), actor=self.owner
                )
        except Exception:
            LOG.exception("falha ao executar a avaliação %s", aid)
            current = self.store.get_assessment(aid)
            target = A.CANCELLED if current.state is A.CANCELLING else A.FAILED
            final = self.store.transition_assessment(
                aid,
                target,
                at=self._clock(),
                actor=self.owner,
                error="falha interna na execução; detalhes no log do servidor",
            )
        self.publish_state(final, self.owner)
