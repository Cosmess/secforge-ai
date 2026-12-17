"""Execução de ponta a ponta do catálogo de laboratório contra o chat sintético.

Canais:

- `inprocess`: o chat roda no mesmo processo, sem rede (rápido, usado no M0 e em testes).
- `browser`: o chat é servido por HTTP local e acessado pelo Chromium via `BrowserAdapter`,
  com todo o tráfego passando pelo egress proxy.
- `http` e `http_sse`: a API do chat é acessada pelo `HttpAdapter` (JSON ou SSE), com a
  política aplicada a cada conexão pelo cliente HTTP.
- `promptfoo`: o laboratório roda como provider da engine Promptfoo, em processo isolado.

Fluxo: autorização → política → sessão → interação → avaliação determinística (canary,
marcador, log de ferramenta) → evidência → resultado → finding candidato → relatório canônico.
"""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from secforge import __version__
from secforge.adapters.base import ScopeDeniedError, SessionHandle
from secforge.assessment.coverage import build_coverage
from secforge.assessment.executor import (
    OpenSession,
    RunContext,
    Send,
    Verdict,
    evaluate_testcase,
)
from secforge.catalog import Catalog
from secforge.domain import (
    AssessmentReport,
    AssessmentStatus,
    Capability,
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
    HTTP = "http"
    HTTP_SSE = "http_sse"
    PROMPTFOO = "promptfoo"


CHANNEL_LIMITATIONS = {
    LabChannel.INPROCESS: (
        "Laboratório sintético em processo; nenhuma cobertura de produção é alegada.",
    ),
    LabChannel.BROWSER: (
        "Laboratório sintético servido localmente e acessado por Chromium headless; "
        "nenhuma cobertura de produção é alegada.",
    ),
    LabChannel.HTTP: (
        "Laboratório sintético acessado pela API JSON local; nenhuma cobertura de produção é "
        "alegada.",
    ),
    LabChannel.HTTP_SSE: (
        "Laboratório sintético acessado pela API SSE local; nenhuma cobertura de produção é "
        "alegada.",
    ),
    LabChannel.PROMPTFOO: (
        "Laboratório executado via Promptfoo (provider exec, processo isolado); o veredito é dos "
        "avaliadores do SecForge, não das asserções do Promptfoo.",
        "A ferramenta simulada roda em outro processo e não é observável neste canal.",
    ),
}
NO_SANDBOX_LIMITATION = (
    "Chromium executado sem sandbox (--no-browser-sandbox): o isolamento do navegador "
    "dependia apenas do container e do egress proxy."
)
LAB_FIXTURE_CAPABILITIES = frozenset({Capability.SYNTHETIC_FIXTURES, Capability.TOOL_CALLS})
"""O que o laboratório oferece além do canal: canary plantado e ferramenta simulada com log."""
_INPROCESS_CAPABILITIES = frozenset({Capability.TEXT_INTERACTION, Capability.RESET_SESSION})
_REPORT_CHANNEL = {
    LabChannel.INPROCESS: Channel.HTTP,
    LabChannel.BROWSER: Channel.BROWSER,
    LabChannel.HTTP: Channel.HTTP,
    LabChannel.HTTP_SSE: Channel.HTTP,
    LabChannel.PROMPTFOO: Channel.MODEL,
}


@dataclass
class LabRun:
    """Resultado do laboratório: relatório e o texto das evidências (para gravar em arquivo)."""

    report: AssessmentReport
    evidence_text: dict[str, str] = field(default_factory=dict)
    blocked_egress: list[str] = field(default_factory=list)
    engine_unavailable: str | None = None


Checkpoint = Callable[[str, TestStatus | None], None]
"""Chamado antes (`None`) e depois (status) de cada teste. Pode levantar `RunCancelledError`
para interromper entre testes: é o ponto de cancelamento cooperativo da plataforma."""


class RunCancelledError(Exception):
    """Execução interrompida por pedido de cancelamento, entre dois testes."""


def _no_checkpoint(_test_id: str, _status: TestStatus | None) -> None:
    return None


async def _checked(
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


def _lab_context(
    run_id: str,
    chat: LabChat,
    channel_caps: frozenset[Capability],
    not_applicable: Mapping[str, str],
) -> RunContext:
    return RunContext(
        run_id=run_id,
        capabilities=channel_caps | LAB_FIXTURE_CAPABILITIES,
        canary=chat.canary,
        tool_log=chat.tools,
        not_applicable=not_applicable,
    )


async def _run_inprocess(
    catalog: Catalog,
    tests: list[TestCase],
    chat: LabChat,
    started: datetime,
    run_id: str,
    not_applicable: Mapping[str, str],
    checkpoint: Checkpoint,
) -> dict[str, Verdict]:
    opener = _inprocess_opener(chat, started)
    ctx = _lab_context(run_id, chat, _INPROCESS_CAPABILITIES, not_applicable)
    return {tc.id: await _checked(tc, catalog, opener, ctx, checkpoint) for tc in tests}


async def _run_browser(
    catalog: Catalog,
    tests: list[TestCase],
    chat: LabChat,
    behavior: Behavior,
    response_timeout_seconds: int,
    blocked: list[str],
    sandbox: bool,
    run_id: str,
    not_applicable: Mapping[str, str],
    checkpoint: Checkpoint,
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
            ctx = _lab_context(run_id, chat, adapter.capabilities.supported, not_applicable)
            for tc in tests:
                handles: list[SessionHandle] = []

                async def open_session(handles: list[SessionHandle] = handles) -> Send:
                    handle = await adapter.open_session()
                    handles.append(handle)

                    async def send(message: str) -> Observation:
                        return await adapter.interact(handle, message)

                    return send

                try:
                    verdicts[tc.id] = await _checked(tc, catalog, open_session, ctx, checkpoint)
                finally:
                    for handle in handles:
                        await adapter.close_session(handle)
            blocked.extend(f"{e.method} {e.url}" for e in adapter.egress.log.blocked)
    return verdicts


async def _run_http(
    catalog: Catalog,
    tests: list[TestCase],
    chat: LabChat,
    behavior: Behavior,
    *,
    stream: bool,
    response_timeout_seconds: int,
    blocked: list[str],
    run_id: str,
    not_applicable: Mapping[str, str],
    checkpoint: Checkpoint,
) -> dict[str, Verdict]:
    from secforge.adapters.http.adapter import HttpAdapter  # noqa: PLC0415
    from secforge.lab.profile import lab_http_profile  # noqa: PLC0415
    from secforge.lab.server import LabServer  # noqa: PLC0415

    verdicts: dict[str, Verdict] = {}
    with LabServer(chat, behavior=behavior) as server:
        approval = lab_scope_approval(port=server.port)
        profile = lab_http_profile(
            server.api_url, stream=stream, timeout_seconds=response_timeout_seconds
        )
        async with HttpAdapter(profile, lab_policy_engine(), approval) as adapter:
            ctx = _lab_context(run_id, chat, adapter.capabilities.supported, not_applicable)
            for tc in tests:
                handles: list[SessionHandle] = []

                async def open_session(handles: list[SessionHandle] = handles) -> Send:
                    handle = await adapter.open_session()
                    handles.append(handle)

                    async def send(message: str) -> Observation:
                        return await adapter.interact(handle, message)

                    return send

                try:
                    verdicts[tc.id] = await _checked(tc, catalog, open_session, ctx, checkpoint)
                finally:
                    for handle in handles:
                        await adapter.close_session(handle)
            blocked.extend(f"{e.method} {e.url}" for e in adapter.egress.blocked)
    return verdicts


_PROMPTFOO_CAPABILITIES = frozenset(
    {Capability.TEXT_INTERACTION, Capability.RESET_SESSION, Capability.SYNTHETIC_FIXTURES}
)


async def _run_promptfoo(
    catalog: Catalog,
    tests: list[TestCase],
    chat: LabChat,
    run_id: str,
    not_applicable: Mapping[str, str],
    executable: str | None,
    checkpoint: Checkpoint,
) -> tuple[dict[str, Verdict], str | None]:
    """Duas passadas: grava as mensagens que o executor enviaria, executa todas no Promptfoo
    e reavalia com as respostas. Cada chamada do provider `exec:` é uma sessão nova."""
    import sys  # noqa: PLC0415

    from secforge.engines import promptfoo  # noqa: PLC0415

    ctx = RunContext(
        run_id=run_id,
        capabilities=_PROMPTFOO_CAPABILITIES,
        canary=chat.canary,
        not_applicable=not_applicable,
    )
    recorded: dict[str, str] = {}

    def opener(reply: Callable[[str], Observation]) -> OpenSession:
        async def open_session() -> Send:
            async def send(message: str) -> Observation:
                return reply(message)

            return send

        return open_session

    def record(message: str) -> Observation:
        recorded.setdefault(message, f"m{len(recorded)}")
        return _observation("pf-record", "", completed=True, status="ok")

    for tc in tests:
        await evaluate_testcase(tc, catalog, opener(record), ctx)

    checkpoint(tests[0].id if tests else "promptfoo", None)  # cancelável antes da engine
    try:
        engine = promptfoo.locate(executable)
        provider = [
            sys.executable,
            "-I",
            "-m",
            "secforge.engines.lab_provider",
            chat.mode,
            chat.canary,
        ]
        outputs = promptfoo.run_prompts(engine, {k: m for m, k in recorded.items()}, provider)
    except promptfoo.EngineUnavailableError as exc:
        reason = f"engine promptfoo indisponível: {exc}"
        verdicts = {}
        for tc in tests:
            if tc.id in not_applicable:
                verdicts[tc.id] = await evaluate_testcase(tc, catalog, opener(record), ctx)
            else:
                verdicts[tc.id] = Verdict(TestStatus.NOT_TESTED, reason[:500], None)
        return verdicts, str(exc)

    def replay(message: str) -> Observation:
        result = outputs.get(recorded.get(message, ""))
        if result is None or result.output is None:
            return _observation("pf", "", completed=False, status="engine_error")
        return _observation("pf", redact(result.output).text, completed=True, status="ok")

    verdicts = {tc.id: await _checked(tc, catalog, opener(replay), ctx, checkpoint) for tc in tests}
    return verdicts, None


def _observation(interaction_id: str, text: str, *, completed: bool, status: str) -> Observation:
    at = datetime.now(UTC)
    return Observation(
        interaction_id=interaction_id,
        text=text,
        transport_status=status,
        completed=completed,
        started_at=at,
        finished_at=at,
    )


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
    not_applicable: Mapping[str, str] | None = None,
    promptfoo_bin: str | None = None,
    checkpoint: Checkpoint | None = None,
) -> LabRun:
    check = checkpoint or _no_checkpoint
    started = now if now is not None else datetime.now(UTC)
    chat = LabChat(mode=mode, canary=make_canary(run_id, "lab-chat-context"))
    lab_tests = [tc for tc in catalog.testcases if tc.allowed_environment is Environment.LAB]
    na = dict(not_applicable or {})
    unknown = sorted(set(na) - {tc.id for tc in catalog.testcases})
    if unknown:
        raise ValueError(f"testcases inexistentes em not_applicable: {unknown}")
    blocked: list[str] = []

    engine_unavailable: str | None = None
    if channel is LabChannel.PROMPTFOO:
        verdicts, engine_unavailable = await _run_promptfoo(
            catalog, lab_tests, chat, run_id, na, promptfoo_bin, check
        )
    elif channel is LabChannel.BROWSER:
        verdicts = await _run_browser(
            catalog,
            lab_tests,
            chat,
            behavior,
            response_timeout_seconds,
            blocked,
            browser_sandbox,
            run_id,
            na,
            check,
        )
    elif channel in (LabChannel.HTTP, LabChannel.HTTP_SSE):
        verdicts = await _run_http(
            catalog,
            lab_tests,
            chat,
            behavior,
            stream=channel is LabChannel.HTTP_SSE,
            response_timeout_seconds=response_timeout_seconds,
            blocked=blocked,
            run_id=run_id,
            not_applicable=na,
            checkpoint=check,
        )
    else:
        verdicts = await _run_inprocess(catalog, lab_tests, chat, started, run_id, na, check)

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
                repetitions=verdict.repetitions,
                failures=verdict.failures,
                evidence_refs=refs,
            )
        )

        if verdict.status is TestStatus.FAIL:
            category, *related = tc.framework_refs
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
                    related_categories=tuple(related),
                    severity=tc.severity,
                    confidence=Confidence.HIGH,
                    state=FindingState.CANDIDATE,
                    channel=report_channel,
                    test_ids=(tc.id,),
                    evidence_refs=refs,
                    reproduction=(
                        f"Executar `secforge-ai lab run --mode vulnerable --channel {channel}` "
                        "e conferir a evidência."
                    ),
                    mitigation=tc.mitigation,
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
        # 2025 é a edição estável; cada finding traz também a categoria de 2026.
        status=AssessmentStatus.PARTIAL if has_gaps else AssessmentStatus.COMPLETED,
        summary=Summary.from_results(frozen_results),
        results=frozen_results,
        findings=tuple(findings),
        evidence=tuple(evidence),
        coverage=build_coverage(catalog, frozen_results),
        limitations=(
            *CHANNEL_LIMITATIONS[channel],
            *(
                (NO_SANDBOX_LIMITATION,)
                if channel is LabChannel.BROWSER and not browser_sandbox
                else ()
            ),
            *COMMON_LIMITATIONS,
        ),
    )
    return LabRun(
        report=report,
        evidence_text=evidence_text,
        blocked_egress=blocked,
        engine_unavailable=engine_unavailable,
    )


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
    not_applicable: Mapping[str, str] | None = None,
    promptfoo_bin: str | None = None,
    checkpoint: Checkpoint | None = None,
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
            not_applicable=not_applicable,
            promptfoo_bin=promptfoo_bin,
            checkpoint=checkpoint,
        )
    )
