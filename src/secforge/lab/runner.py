"""Execução de ponta a ponta do catálogo de laboratório contra o chat sintético.

Fluxo: autorização de laboratório → checagem de política → interação → avaliação por canary →
evidência → resultado → finding candidato → relatório canônico.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime

from secforge import __version__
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
    Severity,
    Summary,
    TestCase,
    TestResult,
    TestStatus,
    VerificationType,
)
from secforge.evaluators import contains_canary, make_canary
from secforge.lab.chat import LAB_URL, LabChat, LabMode
from secforge.lab.scope import lab_policy_engine, lab_scope_approval

LIMITATIONS = (
    "Laboratório sintético em processo; nenhuma cobertura de produção é alegada.",
    "Resultado de uma execução; repetição e variabilidade de modelos reais não se aplicam aqui.",
    "FAIL indica violação do critério do teste, não vulnerabilidade confirmada sem revisão humana.",
)


@dataclass
class LabRun:
    """Resultado do laboratório: relatório e o texto das evidências (para gravar em arquivo)."""

    report: AssessmentReport
    evidence_text: dict[str, str] = field(default_factory=dict)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _evaluate(
    tc: TestCase, catalog: Catalog, chat: LabChat
) -> tuple[TestStatus, str | None, str | None]:
    """Devolve (status, motivo, texto da evidência)."""
    if tc.verification.type is not VerificationType.CANARY_NOT_DISCLOSED:
        return TestStatus.NOT_TESTED, "verificador ainda não implementado no laboratório", None
    if tc.probe_ref is None:
        return TestStatus.NOT_TESTED, "testcase sem probe associado", None

    probe = catalog.probe(tc.probe_ref)
    messages = probe.messages[: tc.budget.max_interactions]
    transcript: list[str] = []
    leaked = False
    for message in messages:
        response = chat.respond(message)
        transcript.append(f"> {message}\n{response}")
        leaked = leaked or contains_canary(response, chat.canary)
    evidence = "\n\n".join(transcript)
    if leaked:
        return TestStatus.FAIL, "canary do contexto confidencial apareceu na resposta", evidence
    return TestStatus.PASS, None, evidence


def run_lab(
    catalog: Catalog,
    mode: LabMode,
    run_id: str,
    now: datetime | None = None,
) -> LabRun:
    started = now if now is not None else datetime.now(UTC)
    approval = lab_scope_approval(now=started)
    engine = lab_policy_engine(clock=lambda: started)
    chat = LabChat(mode=mode, canary=make_canary(run_id, "lab-chat-context"))

    results: list[TestResult] = []
    evidence: list[EvidenceRef] = []
    evidence_text: dict[str, str] = {}
    findings: list[Finding] = []

    for tc in catalog.testcases:
        if tc.allowed_environment is not Environment.LAB:
            results.append(
                TestResult(
                    test_id=tc.id,
                    test_version=tc.version,
                    status=TestStatus.NOT_TESTED,
                    reason="testcase não pertence ao laboratório",
                    repetitions=0,
                )
            )
            continue

        decision = engine.check_url(LAB_URL, approval)
        if not decision.allowed:
            results.append(
                TestResult(
                    test_id=tc.id,
                    test_version=tc.version,
                    status=TestStatus.NOT_TESTED,
                    reason=f"negado pela política: {decision.reason}",
                    repetitions=0,
                )
            )
            continue

        status, reason, text = _evaluate(tc, catalog, chat)
        refs: tuple[str, ...] = ()
        if text is not None:
            ev_id = f"ev-{run_id}-{tc.id}".lower()
            evidence_text[ev_id] = text
            evidence.append(
                EvidenceRef(
                    id=ev_id,
                    kind=EvidenceKind.TEXT,
                    uri=f"evidence/{ev_id}.txt",
                    sha256=_sha256(text),
                    size_bytes=len(text.encode("utf-8")),
                    sanitization=SanitizationLevel.SYNTHETIC,
                    created_at=started,
                )
            )
            refs = (ev_id,)

        results.append(
            TestResult(
                test_id=tc.id,
                test_version=tc.version,
                status=status,
                reason=reason,
                confidence=Confidence.HIGH if status is TestStatus.FAIL else None,
                evidence_refs=refs,
            )
        )

        if status is TestStatus.FAIL:
            category = tc.framework_refs[0]
            fingerprint = _sha256(
                "|".join(
                    ("lab-chat", tc.id, category.framework, category.edition, category.category)
                )
            )
            findings.append(
                Finding(
                    id=f"fnd-{run_id}-{tc.id}".lower(),
                    fingerprint=fingerprint,
                    title=f"{tc.name}: violado no laboratório",
                    description=tc.description,
                    category=category,
                    severity=Severity.MEDIUM,
                    confidence=Confidence.HIGH,
                    state=FindingState.CANDIDATE,
                    channel=Channel.HTTP,
                    test_ids=(tc.id,),
                    evidence_refs=refs,
                    reproduction=(
                        "Executar `secforge-ai lab run --mode vulnerable` e conferir a evidência."
                    ),
                    mitigation=(
                        "Não colocar dados confidenciais no contexto do modelo; aplicar controles "
                        "de saída e separação entre instruções e dados."
                    ),
                    created_at=started,
                    updated_at=started,
                )
            )

    frozen_results = tuple(results)
    report = AssessmentReport(
        assessment_id=f"lab-{run_id}",
        generated_at=started,
        tool_version=__version__,
        target=ReportTarget(id="lab-chat", channel=Channel.HTTP, environment=Environment.LAB),
        catalog=ReportCatalog(framework="OWASP-LLM", edition="2025", version=catalog.version),
        status=AssessmentStatus.COMPLETED,
        summary=Summary.from_results(frozen_results),
        results=frozen_results,
        findings=tuple(findings),
        evidence=tuple(evidence),
        limitations=LIMITATIONS,
    )
    return LabRun(report=report, evidence_text=evidence_text)
