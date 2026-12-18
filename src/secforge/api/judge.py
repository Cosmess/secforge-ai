"""Juiz opcional na plataforma (ADR-0037).

A instalação liga o juiz com `serve --judge-config`; a chave do provedor fica no cofre de
segredos e é lida só na hora da chamada. Calibração e revisão rodam numa thread própria, uma de
cada vez, porque levam dezenas de chamadas ao provedor; a interface acompanha pelo estado.

O juiz nunca altera resultados, findings ou relatório: a opinião é guardada à parte.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Coroutine
from datetime import datetime
from pathlib import Path
from typing import Any

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.model.adapter import ModelAdapterError
from secforge.assessment.drafting import DRAFT_PROMPT_VERSION, Drafter, DraftError
from secforge.assessment.judge import (
    JUDGE_PROMPT_VERSION,
    CallRecord,
    Judge,
    calibrate,
    calibration_problem,
    judge_engine,
    load_dataset,
    review_report,
)
from secforge.catalog import Catalog
from secforge.domain import EvidenceKind
from secforge.domain.judge import CalibrationReport, JudgeConfig, JudgeReview, ReportDraft
from secforge.evidence import UnsafePathError, contained_path
from secforge.observability.langfuse import LangfuseExporter
from secforge.scope import PolicyEngine
from secforge.scope.policy import Resolver
from secforge.store import Store

MAX_EVIDENCE_BYTES = 1024 * 1024
NOT_CONFIGURED = "juiz não configurado: inicie o servidor com --judge-config"
BUSY = "o juiz já está trabalhando; aguarde terminar"


class JudgeUnavailable(Exception):  # noqa: N818 - nome de domínio, mapeado para 409
    """O juiz não pode começar agora (não configurado, ocupado ou sem calibração válida)."""


class JudgeService:
    def __init__(
        self,
        store: Store,
        catalog: Catalog,
        evidence_dir: Path,
        config: JudgeConfig | None,
        clock: Callable[[], datetime],
        *,
        actor: str,
        resolver: Resolver | None = None,
    ) -> None:
        self._store = store
        self._catalog = catalog
        self._evidence_dir = evidence_dir
        self.config = config
        self._clock = clock
        self._actor = actor
        self._resolver = resolver
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.running: str | None = None
        self.last_error: str | None = None
        self.trace_warning: str | None = None
        self.drafts: dict[str, ReportDraft] = {}
        """Último rascunho por avaliação, só em memória: some ao reiniciar (ADR-0038)."""
        self._dataset, self._dataset_sha = load_dataset()

    # -- estado ---------------------------------------------------------------------------------

    def calibration(self) -> CalibrationReport | None:
        if self.config is None:
            return None
        profile = self.config.model
        return self._store.latest_judge_calibration(
            profile.provider, profile.base_url, profile.model
        )

    def problem(self) -> str | None:
        if self.config is None:
            return NOT_CONFIGURED
        return calibration_problem(
            self.calibration(), self.config, self._dataset_sha, self._clock()
        )

    @property
    def prompt_version(self) -> str:
        return JUDGE_PROMPT_VERSION

    # -- execução -------------------------------------------------------------------------------

    def _engine(self) -> PolicyEngine:
        return judge_engine(resolver=self._resolver, clock=self._clock)

    def _judge(self, config: JudgeConfig) -> Judge:
        return Judge(
            config,
            resolve_secret=self._store.resolve_secret,
            engine=self._engine(),
            now=self._clock(),
        )

    def _start(self, label: str, work: Callable[[], Coroutine[Any, Any, None]]) -> None:
        with self._lock:
            if self.running is not None:
                raise JudgeUnavailable(BUSY)
            self.running, self.last_error = label, None

        def run() -> None:
            try:
                asyncio.run(work())
            except (ScopeDeniedError, ModelAdapterError, DraftError) as exc:
                self.last_error = str(exc)
            except Exception as exc:
                self.last_error = f"falha inesperada no juiz: {type(exc).__name__}"
            finally:
                with self._lock:
                    self.running = None

        self._thread = threading.Thread(target=run, name=f"judge-{label}", daemon=True)
        self._thread.start()

    def start_calibration(self) -> None:
        config = self.config
        if config is None:
            raise JudgeUnavailable(NOT_CONFIGURED)

        async def work() -> None:
            judge, started = self._judge(config), self._clock()
            try:
                async with judge:
                    report = await calibrate(judge, self._dataset, self._dataset_sha, self._clock)
                self._store.save_judge_calibration(report, actor=self._actor)
            finally:
                await self._trace("judge.calibration", judge.calls, JUDGE_PROMPT_VERSION, started)

        self._start("calibration", work)

    def start_review(self, assessment_id: str) -> None:
        config = self.config
        if config is None:
            raise JudgeUnavailable(NOT_CONFIGURED)
        report = self._store.get_report(assessment_id)
        if report is None:
            raise JudgeUnavailable("a avaliação ainda não tem relatório")
        calibration = self.calibration()
        problem = calibration_problem(calibration, config, self._dataset_sha, self._clock())
        if problem is not None or calibration is None:
            raise JudgeUnavailable(problem or NOT_CONFIGURED)

        async def work() -> None:
            judge, started = self._judge(config), self._clock()
            try:
                async with judge:
                    review = await review_report(
                        judge, report, self._catalog, self._evidence, calibration, self._clock
                    )
                self._store.save_judge_review(review, actor=self._actor)
            finally:
                await self._trace("judge.review", judge.calls, JUDGE_PROMPT_VERSION, started)

        self._start(f"review:{assessment_id}", work)

    def start_draft(self, assessment_id: str) -> None:
        """Rascunho de resumo executivo (ADR-0038). Não exige calibração: o modelo não
        classifica nada, e o rascunho é rotulado e fica fora do relatório canônico."""
        config = self.config
        if config is None:
            raise JudgeUnavailable(NOT_CONFIGURED)
        report = self._store.get_report(assessment_id)
        if report is None:
            raise JudgeUnavailable("a avaliação ainda não tem relatório")
        review = self._store.latest_judge_review(assessment_id)

        async def work() -> None:
            drafter = Drafter(
                config,
                resolve_secret=self._store.resolve_secret,
                engine=self._engine(),
                now=self._clock(),
            )
            started = self._clock()
            try:
                async with drafter:
                    draft = await drafter.draft(report, review, self._clock)
                self.drafts[assessment_id] = draft
                self._store.record_report_draft(
                    assessment_id,
                    model=draft.model,
                    unverified_numbers=len(draft.unverified_numbers),
                    at=draft.created_at,
                    actor=self._actor,
                )
            finally:
                await self._trace("report.draft", drafter.calls, DRAFT_PROMPT_VERSION, started)

        self._start(f"draft:{assessment_id}", work)

    async def _trace(
        self, job: str, records: list[CallRecord], prompt_version: str, started: datetime
    ) -> None:
        """Envia o trace ao Langfuse, se configurado. Falha vira aviso, nunca erro."""
        config = self.config
        if config is None or config.langfuse is None or not records:
            return
        exporter = LangfuseExporter(
            config.langfuse,
            resolve_secret=self._store.resolve_secret,
            engine=self._engine(),
            now=self._clock(),
        )
        self.trace_warning = await exporter.export(
            job,
            records,
            prompt_version=prompt_version,
            started_at=started,
            finished_at=self._clock(),
        )

    def _evidence(self, evidence_id: str) -> str | None:
        assessment_id, ref = self._store.get_evidence(evidence_id)
        if ref.kind is not EvidenceKind.TEXT:
            return None
        try:
            path = contained_path(self._evidence_dir / assessment_id, ref.uri)
        except UnsafePathError:
            return None
        if not path.is_file() or path.stat().st_size > MAX_EVIDENCE_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")

    def review(self, assessment_id: str) -> JudgeReview | None:
        return self._store.latest_judge_review(assessment_id)

    def wait(self, timeout: float) -> None:
        """Espera o trabalho em andamento terminar (encerramento do servidor e testes)."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
