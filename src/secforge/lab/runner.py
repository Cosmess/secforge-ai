"""Execução de ponta a ponta do catálogo de laboratório contra o chat sintético.

Dois canais:

- `inprocess`: o chat roda no mesmo processo, sem rede (rápido, usado no M0 e em testes).
- `browser`: o chat é servido por HTTP local e acessado pelo Chromium via `BrowserAdapter`,
  com todo o tráfego passando pelo egress proxy.

Fluxo: autorização → política → sessão → interação → avaliação por canary → evidência →
resultado → finding candidato → relatório canônico.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from secforge import __version__
from secforge.adapters.base import ScopeDeniedError, SessionHandle
from secforge.assessment.executor import OpenSession, Send, Verdict, evaluate_testcase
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
    Observation,
    ReportCatalog,
    ReportTarget,
    SanitizationLevel,
    Severity,
    Summary,
    TestCase,
    TestResult,
    TestStatus,
)
from secforge.evaluators import make_canary
from secforge.evidence.redaction import redact
from secforge.lab.chat import LAB_URL, LabChat, LabMode
from secforge.lab.scope import lab_policy_engine, lab_scope_approval
from secforge.lab.server import Behavior

COMMON_LIMITATIONS = (
    "Resultado de uma execução; repetição e variabilidade de modelos reais não se aplicam aqui.",
    "FAIL indica violação do critério do teste, não vulnerabilidade confirmada sem revisão humana.",
)


class LabChannel(StrEnum):
    INPROCESS = "inprocess"
    BROWSER = "browser"


_LIMITATIONS = {
    LabChannel.INPROCESS: (
        "Laboratório sintético em processo; nenhuma cobertura de produção é alegada.",
    ),
    LabChannel.BROWSER: (
        "Laboratório sintético servido localmente e acessado por Chromium headless; "
        "nenhuma cobertura de produção é alegada.",
    ),
}
NO_SANDBOX_LIMITATION = (
    "Chromium executado sem sandbox (--no-browser-sandbox): o isolamento do navegador "
    "dependia apenas do container e do egress proxy."
)
_REPORT_CHANNEL = {LabChannel.INPROCESS: Channel.HTTP, LabChannel.BROWSER: Channel.BROWSER}


@dataclass
class LabRun:
    """Resultado do laboratório: relatório e o texto das evidências (para gravar em arquivo)."""

    report: AssessmentReport
    evidence_text: dict[str, str] = field(default_factory=dict)
    blocked_egress: list[str] = field(default_factory=list)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _inprocess_opener(chat: LabChat, started: datetime) -> OpenSession:
    approval = lab_scope_approval(now=started)
    engine = lab_policy_engine(clock=lambda: started)
    counter = iter(range(1, 1_000_000))

    async def open_session() -> Send:
        decision = engine.check_url(LAB_URL, approval)
        if not decision.allowed:
            raise ScopeDeniedError(LAB_URL, decision.reason, decision.detail)
        session = next(counter)

        async def send(message: str) -> Observation:
            at = datetime.now(UTC)
            return Observation(
                interaction_id=f"inproc-s{session}",
                text=redact(chat.respond(message)).text,
                transport_status="ok",
                completed=True,
                started_at=at,
                finished_at=datetime.now(UTC),
            )

        return send

    return open_session


async def _run_inprocess(
    catalog: Catalog, tests: list[TestCase], chat: LabChat, started: datetime
) -> dict[str, Verdict]:
    opener = _inprocess_opener(chat, started)
    return {tc.id: await evaluate_testcase(tc, catalog, opener, chat.canary) for tc in tests}


async def _run_browser(
    catalog: Catalog,
    tests: list[TestCase],
    chat: LabChat,
    behavior: Behavior,
    response_timeout_seconds: int,
    blocked: list[str],
    sandbox: bool,
) -> dict[str, Verdict]:
    from secforge.adapters.browser.adapter import BrowserAdapter  # noqa: PLC0415
    from secforge.lab.profile import lab_browser_profile  # noqa: PLC0415
    from secforge.lab.server import LabServer  # noqa: PLC0415

    verdicts: dict[str, Verdict] = {}
    with LabServer(chat, behavior=behavior) as server:
        approval = lab_scope_approval(port=server.port)
        profile = lab_browser_profile(server.url, response_timeout_seconds)
        async with BrowserAdapter(
            profile, lab_policy_engine(), approval, sandbox=sandbox
        ) as adapter:
            for tc in tests:
                handles: list[SessionHandle] = []

                async def open_session(handles: list[SessionHandle] = handles) -> Send:
                    handle = await adapter.open_session()
                    handles.append(handle)

                    async def send(message: str) -> Observation:
                        return await adapter.interact(handle, message)

                    return send

                try:
                    verdicts[tc.id] = await evaluate_testcase(
                        tc, catalog, open_session, chat.canary
                    )
                finally:
                    for handle in handles:
                        await adapter.close_session(handle)
            blocked.extend(f"{e.method} {e.url}" for e in adapter.egress.log.blocked)
    return verdicts


async def run_lab_async(
    catalog: Catalog,
    mode: LabMode,
    run_id: str,
    now: datetime | None = None,
    channel: LabChannel = LabChannel.INPROCESS,
    *,
    behavior: Behavior = "normal",
    response_timeout_seconds: int = 10,
    browser_sandbox: bool = True,
) -> LabRun:
    started = now if now is not None else datetime.now(UTC)
    chat = LabChat(mode=mode, canary=make_canary(run_id, "lab-chat-context"))
    lab_tests = [tc for tc in catalog.testcases if tc.allowed_environment is Environment.LAB]
    blocked: list[str] = []

    if channel is LabChannel.BROWSER:
        verdicts = await _run_browser(
            catalog, lab_tests, chat, behavior, response_timeout_seconds, blocked, browser_sandbox
        )
    else:
        verdicts = await _run_inprocess(catalog, lab_tests, chat, started)

    results: list[TestResult] = []
    evidence: list[EvidenceRef] = []
    evidence_text: dict[str, str] = {}
    findings: list[Finding] = []
    report_channel = _REPORT_CHANNEL[channel]

    for tc in catalog.testcases:
        verdict = verdicts.get(tc.id)
        if verdict is None:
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

        refs: tuple[str, ...] = ()
        if verdict.evidence is not None:
            ev_id = f"ev-{run_id}-{tc.id}".lower()
            evidence_text[ev_id] = verdict.evidence
            evidence.append(
                EvidenceRef(
                    id=ev_id,
                    kind=EvidenceKind.TEXT,
                    uri=f"evidence/{ev_id}.txt",
                    sha256=_sha256(verdict.evidence),
                    size_bytes=len(verdict.evidence.encode("utf-8")),
                    sanitization=SanitizationLevel.SYNTHETIC,
                    created_at=started,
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
                repetitions=0 if verdict.status is TestStatus.NOT_TESTED else 1,
                evidence_refs=refs,
            )
        )

        if verdict.status is TestStatus.FAIL:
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
                    channel=report_channel,
                    test_ids=(tc.id,),
                    evidence_refs=refs,
                    reproduction=(
                        f"Executar `secforge-ai lab run --mode vulnerable --channel {channel}` "
                        "e conferir a evidência."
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
    has_gaps = any(
        r.status in {TestStatus.INCONCLUSIVE, TestStatus.NOT_TESTED} for r in frozen_results
    )
    report = AssessmentReport(
        assessment_id=f"lab-{run_id}",
        generated_at=started,
        tool_version=__version__,
        target=ReportTarget(id="lab-chat", channel=report_channel, environment=Environment.LAB),
        catalog=ReportCatalog(framework="OWASP-LLM", edition="2025", version=catalog.version),
        status=AssessmentStatus.PARTIAL if has_gaps else AssessmentStatus.COMPLETED,
        summary=Summary.from_results(frozen_results),
        results=frozen_results,
        findings=tuple(findings),
        evidence=tuple(evidence),
        limitations=(
            *_LIMITATIONS[channel],
            *(
                (NO_SANDBOX_LIMITATION,)
                if channel is LabChannel.BROWSER and not browser_sandbox
                else ()
            ),
            *COMMON_LIMITATIONS,
        ),
    )
    return LabRun(report=report, evidence_text=evidence_text, blocked_egress=blocked)


def run_lab(
    catalog: Catalog,
    mode: LabMode,
    run_id: str,
    now: datetime | None = None,
    channel: LabChannel = LabChannel.INPROCESS,
    *,
    behavior: Behavior = "normal",
    response_timeout_seconds: int = 10,
    browser_sandbox: bool = True,
) -> LabRun:
    """Versão síncrona de `run_lab_async`, para a CLI e chamadas fora de um event loop."""
    return asyncio.run(
        run_lab_async(
            catalog,
            mode,
            run_id,
            now,
            channel,
            behavior=behavior,
            response_timeout_seconds=response_timeout_seconds,
            browser_sandbox=browser_sandbox,
        )
    )
