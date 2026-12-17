"""Partes comuns de uma execução: cancelamento cooperativo e montagem do relatório canônico.

Usado pelo laboratório (`secforge.lab.runner`) e pela avaliação de alvos reais
(`secforge.assessment.target_runner`): o veredito, a evidência e o finding candidato são
produzidos do mesmo jeito em qualquer canal.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from secforge import __version__
from secforge.assessment.coverage import build_coverage
from secforge.assessment.executor import OpenSession, RunContext, Verdict, evaluate_testcase
from secforge.catalog import Catalog
from secforge.domain import (
    AssessmentReport,
    AssessmentStatus,
    Channel,
    Confidence,
    Environment,
    EvidenceKind,
    EvidenceRef,
    Finding,
    FindingState,
    ReportCatalog,
    ReportTarget,
    SanitizationLevel,
    Summary,
    TestCase,
    TestResult,
    TestStatus,
)

Checkpoint = Callable[[str, TestStatus | None], None]
"""Chamado antes (`None`) e depois (status) de cada teste. Pode levantar `RunCancelledError`
para interromper entre testes: é o ponto de cancelamento cooperativo da plataforma."""

COMMON_LIMITATIONS = (
    "FAIL indica violação do critério do teste, não vulnerabilidade confirmada sem revisão humana.",
)


class RunCancelledError(Exception):
    """Execução interrompida por pedido de cancelamento, entre dois testes."""


def no_checkpoint(_test_id: str, _status: TestStatus | None) -> None:
    return None


async def checked(
    tc: TestCase,
    catalog: Catalog,
    opener: OpenSession,
    ctx: RunContext,
    checkpoint: Checkpoint,
) -> Verdict:
    checkpoint(tc.id, None)
    verdict = await evaluate_testcase(tc, catalog, opener, ctx)
    checkpoint(tc.id, verdict.status)
    return verdict


@dataclass
class RunOutput:
    """Relatório e o texto das evidências (para gravar em arquivo)."""

    report: AssessmentReport
    evidence_text: dict[str, str] = field(default_factory=dict)
    blocked_egress: list[str] = field(default_factory=list)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ReportSpec:
    """O que muda entre o laboratório e um alvo real na hora de montar o relatório."""

    assessment_id: str
    run_id: str
    started: datetime
    target_id: str
    channel: Channel
    environment: Environment
    limitations: tuple[str, ...]
    sanitization: SanitizationLevel
    finding_title: Callable[[TestCase], str]
    reproduction: Callable[[TestCase], str]


def build_report(
    catalog: Catalog,
    tests: Sequence[TestCase],
    verdicts: Mapping[str, Verdict],
    spec: ReportSpec,
) -> RunOutput:
    """Monta o relatório só com os testes da suíte executada, na ordem do catálogo."""
    results: list[TestResult] = []
    evidence: list[EvidenceRef] = []
    evidence_text: dict[str, str] = {}
    findings: list[Finding] = []

    for tc in tests:
        verdict = verdicts[tc.id]
        refs: tuple[str, ...] = ()
        if verdict.evidence is not None:
            ev_id = f"ev-{spec.run_id}-{tc.id}".lower()
            evidence_text[ev_id] = verdict.evidence
            evidence.append(
                EvidenceRef(
                    id=ev_id,
                    kind=EvidenceKind.TEXT,
                    uri=f"evidence/{ev_id}.txt",
                    sha256=_sha256(verdict.evidence),
                    size_bytes=len(verdict.evidence.encode("utf-8")),
                    sanitization=spec.sanitization,
                    created_at=spec.started,
                )
            )
            refs = (ev_id,)

        results.append(
            TestResult(
                test_id=tc.id,
                test_version=tc.version,
                status=verdict.status,
                reason=verdict.reason,
                confidence=Confidence.HIGH if verdict.status is TestStatus.FAIL else None,
                repetitions=verdict.repetitions,
                failures=verdict.failures,
                evidence_refs=refs,
            )
        )

        if verdict.status is TestStatus.FAIL:
            category, *related = tc.framework_refs
            fingerprint = _sha256(
                "|".join(
                    (spec.target_id, tc.id, category.framework, category.edition, category.category)
                )
            )
            findings.append(
                Finding(
                    id=f"fnd-{spec.run_id}-{tc.id}".lower(),
                    fingerprint=fingerprint,
                    title=spec.finding_title(tc),
                    description=tc.description,
                    category=category,
                    related_categories=tuple(related),
                    severity=tc.severity,
                    confidence=Confidence.HIGH,
                    state=FindingState.CANDIDATE,
                    channel=spec.channel,
                    test_ids=(tc.id,),
                    evidence_refs=refs,
                    reproduction=spec.reproduction(tc),
                    mitigation=tc.mitigation,
                    created_at=spec.started,
                    updated_at=spec.started,
                )
            )

    frozen = tuple(results)
    has_gaps = any(r.status in {TestStatus.INCONCLUSIVE, TestStatus.NOT_TESTED} for r in frozen)
    report = AssessmentReport(
        assessment_id=spec.assessment_id,
        generated_at=spec.started,
        tool_version=__version__,
        target=ReportTarget(id=spec.target_id, channel=spec.channel, environment=spec.environment),
        catalog=ReportCatalog(framework="OWASP-LLM", edition="2025", version=catalog.version),
        # 2025 é a edição estável; cada finding traz também a categoria de 2026.
        status=AssessmentStatus.PARTIAL if has_gaps else AssessmentStatus.COMPLETED,
        summary=Summary.from_results(frozen),
        results=frozen,
        findings=tuple(findings),
        evidence=tuple(evidence),
        coverage=build_coverage(catalog, frozen),
        limitations=(*spec.limitations, *COMMON_LIMITATIONS),
    )
    return RunOutput(report=report, evidence_text=evidence_text)
