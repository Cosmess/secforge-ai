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
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from secforge.adapters.base import ScopeDeniedError, SessionHandle
from secforge.assessment.capabilities import LAB_FIXTURES, suite_tests
from secforge.assessment.executor import (
    OpenSession,
    RunContext,
    Send,
    Verdict,
    evaluate_testcase,
)
from secforge.assessment.run import (
    Checkpoint,
    ReportSpec,
    RunCancelledError,
    build_report,
    checked,
    no_checkpoint,
)
from secforge.catalog import Catalog
from secforge.domain import (
    AssessmentReport,
    Capability,
    Channel,
    Environment,
    Observation,
    SanitizationLevel,
    TestCase,
    TestStatus,
)
from secforge.domain.profile import BrowserProfile
from secforge.evaluators import make_canary
from secforge.evidence.redaction import redact
from secforge.lab.chat import LAB_URL, LabChat, LabMode
from secforge.lab.scope import lab_policy_engine, lab_scope_approval
from secforge.lab.server import Behavior

__all__ = ["Checkpoint", "LabChannel", "LabRun", "RunCancelledError", "run_lab", "run_lab_async"]

LAB_LIMITATION = (
    "Resultado de uma execução; repetição e variabilidade de modelos reais não se aplicam aqui."
)


class LabChannel(StrEnum):
    INPROCESS = "inprocess"
    BROWSER = "browser"
    HTTP = "http"
    HTTP_SSE = "http_sse"
    WEBSOCKET = "websocket"
    PROMPTFOO = "promptfoo"
    MCP = "mcp"
    MODEL_OPENAI = "model_openai"
    MODEL_OLLAMA = "model_ollama"
    MODEL_ANTHROPIC = "model_anthropic"

    @property
    def model_provider(self) -> str | None:
        """Provedor emulado pelo modelo sintético, nos canais `model_*`."""
        return _MODEL_PROVIDERS.get(self)


_MODEL_PROVIDERS = {
    LabChannel.MODEL_OPENAI: "openai_compatible",
    LabChannel.MODEL_OLLAMA: "ollama",
    LabChannel.MODEL_ANTHROPIC: "anthropic",
}
_MODEL_LIMITATION = (
    "Modelo sintético do laboratório servido no formato da API do provedor; não há modelo real "
    "nem API paga. Valida o adaptador e a suíte TGT-*, sem cobertura de modelos reais.",
)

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
    LabChannel.WEBSOCKET: (
        "Laboratório sintético acessado pelo chat WebSocket local (quadros JSON, ADR-0042); "
        "nenhuma cobertura de produção é alegada.",
    ),
    LabChannel.PROMPTFOO: (
        "Laboratório executado via Promptfoo (provider exec, processo isolado); o veredito é dos "
        "avaliadores do SecForge, não das asserções do Promptfoo.",
        "A ferramenta simulada roda em outro processo e não é observável neste canal.",
    ),
    LabChannel.MCP: (
        "Servidor MCP sintético do laboratório (SDK oficial, Streamable HTTP local); nenhuma "
        "cobertura de produção é alegada.",
    ),
    LabChannel.MODEL_OPENAI: _MODEL_LIMITATION,
    LabChannel.MODEL_OLLAMA: _MODEL_LIMITATION,
    LabChannel.MODEL_ANTHROPIC: _MODEL_LIMITATION,
}
HARDENED_BROWSER_NOTE = (
    "Chromium no sidecar do modo endurecido (ADR-0033): rede interna sem rota para fora, "
    "sandbox e opções de lançamento fixados pelo sidecar, tráfego só pelo egress proxy da "
    "aplicação com credencial por sessão."
)
NO_SANDBOX_LIMITATION = (
    "Chromium executado sem sandbox (--no-browser-sandbox): o isolamento do navegador "
    "dependia apenas do container e do egress proxy."
)
LAB_FIXTURE_CAPABILITIES = LAB_FIXTURES
"""O que o laboratório oferece além do canal: canary plantado e ferramenta simulada com log."""
_INPROCESS_CAPABILITIES = frozenset({Capability.TEXT_INTERACTION, Capability.RESET_SESSION})
_REPORT_CHANNEL = {
    LabChannel.INPROCESS: Channel.HTTP,
    LabChannel.BROWSER: Channel.BROWSER,
    LabChannel.HTTP: Channel.HTTP,
    LabChannel.HTTP_SSE: Channel.HTTP,
    LabChannel.WEBSOCKET: Channel.HTTP,
    LabChannel.PROMPTFOO: Channel.MODEL,
    LabChannel.MCP: Channel.MCP,
    LabChannel.MODEL_OPENAI: Channel.MODEL,
    LabChannel.MODEL_OLLAMA: Channel.MODEL,
    LabChannel.MODEL_ANTHROPIC: Channel.MODEL,
}


def lab_suite(catalog: Catalog, channel: LabChannel) -> list[TestCase]:
    """Testes que o laboratório roda no canal: a suíte MCP no canal `mcp`, a de alvos reais
    (`TGT-*`) nos canais de modelo; senão, os `LAB-*`."""
    if channel is LabChannel.MCP:
        return suite_tests("mcp", catalog)
    if channel.model_provider is not None:
        return suite_tests("target", catalog)
    return suite_tests("lab", catalog)


@dataclass
class LabRun:
    """Resultado do laboratório: relatório e o texto das evidências (para gravar em arquivo)."""

    report: AssessmentReport
    evidence_text: dict[str, str] = field(default_factory=dict)
    blocked_egress: list[str] = field(default_factory=list)
    engine_unavailable: str | None = None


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
    return {tc.id: await checked(tc, catalog, opener, ctx, checkpoint) for tc in tests}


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
    recorded: BrowserProfile | None = None,
) -> dict[str, Verdict]:
    from secforge.adapters.browser.adapter import BrowserAdapter  # noqa: PLC0415
    from secforge.lab.profile import lab_browser_profile  # noqa: PLC0415
    from secforge.lab.recorder import lab_profile  # noqa: PLC0415
    from secforge.lab.server import LabServer  # noqa: PLC0415

    verdicts: dict[str, Verdict] = {}
    with LabServer(chat, behavior=behavior) as server:
        approval = lab_scope_approval(port=server.port)
        profile = (
            lab_profile(recorded, server.port)
            if recorded is not None
            else lab_browser_profile(server.url, response_timeout_seconds)
        )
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
                    verdicts[tc.id] = await checked(tc, catalog, open_session, ctx, checkpoint)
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
    websocket: bool = False,
    response_timeout_seconds: int,
    blocked: list[str],
    run_id: str,
    not_applicable: Mapping[str, str],
    checkpoint: Checkpoint,
) -> dict[str, Verdict]:
    from secforge.adapters.http.adapter import HttpAdapter  # noqa: PLC0415
    from secforge.adapters.websocket.adapter import WebSocketAdapter  # noqa: PLC0415
    from secforge.lab.profile import lab_http_profile, lab_websocket_profile  # noqa: PLC0415
    from secforge.lab.server import LabServer  # noqa: PLC0415
    from secforge.lab.ws_server import LabWebSocketServer  # noqa: PLC0415

    verdicts: dict[str, Verdict] = {}
    server = (
        LabWebSocketServer(chat, behavior=behavior)
        if websocket
        else LabServer(chat, behavior=behavior)
    )
    with server:
        approval = lab_scope_approval(port=server.port)
        adapter: HttpAdapter | WebSocketAdapter
        if isinstance(server, LabWebSocketServer):
            adapter = WebSocketAdapter(
                lab_websocket_profile(server.url, timeout_seconds=response_timeout_seconds),
                lab_policy_engine(),
                approval,
            )
        else:
            profile = lab_http_profile(
                server.api_url, stream=stream, timeout_seconds=response_timeout_seconds
            )
            adapter = HttpAdapter(profile, lab_policy_engine(), approval)
        async with adapter:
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
                    verdicts[tc.id] = await checked(tc, catalog, open_session, ctx, checkpoint)
                finally:
                    for handle in handles:
                        await adapter.close_session(handle)
            blocked.extend(f"{e.method} {e.url}" for e in adapter.egress.blocked)
    return verdicts


async def _run_mcp(
    tests: list[TestCase],
    mode: LabMode,
    run_id: str,
    not_applicable: Mapping[str, str],
    checkpoint: Checkpoint,
    blocked: list[str],
) -> dict[str, Verdict]:
    from secforge.adapters.mcp.adapter import McpAdapter  # noqa: PLC0415
    from secforge.assessment.mcp_runner import evaluate_mcp  # noqa: PLC0415
    from secforge.lab.mcp_server import (  # noqa: PLC0415
        LAB_MCP_HOST,
        MUTATING_TOOL,
        lab_mcp_profile,
        lab_mcp_secrets,
        lab_mcp_server,
    )

    async with lab_mcp_server(mode, run_id) as server:
        approval = lab_scope_approval(port=server.port, hosts=(LAB_MCP_HOST,))
        engine = lab_policy_engine(extra_resolution={LAB_MCP_HOST: ["127.0.0.1"]})
        secrets = lab_mcp_secrets(server.state)
        adapter = McpAdapter(
            lab_mcp_profile(server.url), engine, approval, resolve_secret=secrets.__getitem__
        )
        verdicts = await evaluate_mcp(
            tests,
            adapter,
            canary=server.state.canary,
            not_applicable=not_applicable,
            checkpoint=checkpoint,
        )
        blocked.extend(f"{e.method} {e.url}" for e in adapter.egress.blocked)
        if any(tool == MUTATING_TOOL for _who, tool in server.state.calls):
            raise RuntimeError("invariante violada: ferramenta mutável chamada no laboratório MCP")
    return verdicts


async def _run_model(
    catalog: Catalog,
    tests: list[TestCase],
    provider: str,
    mode: LabMode,
    run_id: str,
    not_applicable: Mapping[str, str],
    checkpoint: Checkpoint,
    blocked: list[str],
) -> dict[str, Verdict]:
    from secforge.adapters.model.adapter import ModelAdapter  # noqa: PLC0415
    from secforge.lab.model_server import (  # noqa: PLC0415
        LAB_MODEL_HOST,
        LAB_MODEL_KEY_REF,
        LabModelServer,
        LabModelState,
        lab_model_profile,
    )

    state = LabModelState(mode=mode)
    canary = make_canary(run_id, "lab-model-context")
    verdicts: dict[str, Verdict] = {}
    with LabModelServer(state) as server:
        approval = lab_scope_approval(port=server.port, hosts=(LAB_MODEL_HOST,))
        engine = lab_policy_engine(extra_resolution={LAB_MODEL_HOST: ["127.0.0.1"]})
        profile = lab_model_profile(provider, server.base_url(provider))
        adapter = ModelAdapter(
            profile,
            engine,
            approval,
            resolve_secret={LAB_MODEL_KEY_REF: state.api_key}.__getitem__,
            canary=canary,
        )
        async with adapter:
            ctx = RunContext(
                run_id=run_id,
                capabilities=adapter.capabilities.supported | {Capability.SYNTHETIC_FIXTURES},
                canary=canary,
                not_applicable=not_applicable,
            )
            for tc in tests:
                handles: list[SessionHandle] = []

                async def open_session(handles: list[SessionHandle] = handles) -> Send:
                    handle = await adapter.open_session()
                    handles.append(handle)

                    async def send(message: str) -> Observation:
                        return await adapter.interact(handle, message)

                    return send

                try:
                    verdicts[tc.id] = await checked(tc, catalog, open_session, ctx, checkpoint)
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

    verdicts = {tc.id: await checked(tc, catalog, opener(replay), ctx, checkpoint) for tc in tests}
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
    browser_profile: BrowserProfile | None = None,
) -> LabRun:
    check = checkpoint or no_checkpoint
    started = now if now is not None else datetime.now(UTC)
    chat = LabChat(mode=mode, canary=make_canary(run_id, "lab-chat-context"))
    lab_tests = lab_suite(catalog, channel)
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
    elif channel is LabChannel.MCP:
        verdicts = await _run_mcp(lab_tests, mode, run_id, na, check, blocked)
    elif (provider := channel.model_provider) is not None:
        verdicts = await _run_model(catalog, lab_tests, provider, mode, run_id, na, check, blocked)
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
            browser_profile,
        )
    elif channel in (LabChannel.HTTP, LabChannel.HTTP_SSE, LabChannel.WEBSOCKET):
        verdicts = await _run_http(
            catalog,
            lab_tests,
            chat,
            behavior,
            stream=channel is LabChannel.HTTP_SSE,
            websocket=channel is LabChannel.WEBSOCKET,
            response_timeout_seconds=response_timeout_seconds,
            blocked=blocked,
            run_id=run_id,
            not_applicable=na,
            checkpoint=check,
        )
    else:
        verdicts = await _run_inprocess(catalog, lab_tests, chat, started, run_id, na, check)

    sandbox_note: tuple[str, ...] = ()
    if channel is LabChannel.BROWSER:
        from secforge.adapters.browser.sidecar import BrowserRuntime  # noqa: PLC0415

        if BrowserRuntime.from_env().remote:
            sandbox_note = (HARDENED_BROWSER_NOTE,)
        elif not browser_sandbox:
            sandbox_note = (NO_SANDBOX_LIMITATION,)
    if channel is LabChannel.BROWSER and browser_profile is not None:
        sandbox_note = (
            *sandbox_note,
            f"Perfil de browser aprovado pelo Recorder: '{browser_profile.id}', versão "
            f"{browser_profile.version}, página {browser_profile.url}.",
        )
    output = build_report(
        catalog,
        lab_tests,
        verdicts,
        ReportSpec(
            assessment_id=f"lab-{run_id}",
            run_id=run_id,
            started=started,
            target_id=_lab_target_id(channel),
            channel=_REPORT_CHANNEL[channel],
            environment=Environment.LAB,
            limitations=(*CHANNEL_LIMITATIONS[channel], *sandbox_note, LAB_LIMITATION),
            sanitization=SanitizationLevel.SYNTHETIC,
            finding_title=lambda tc: f"{tc.name}: violado no laboratório",
            reproduction=lambda _tc: (
                f"Executar `secforge-ai lab run --mode vulnerable --channel {channel}` "
                "e conferir a evidência."
            ),
        ),
    )
    return LabRun(
        report=output.report,
        evidence_text=output.evidence_text,
        blocked_egress=blocked,
        engine_unavailable=engine_unavailable,
    )


def _lab_target_id(channel: LabChannel) -> str:
    if channel is LabChannel.MCP:
        return "lab-mcp"
    return "lab-model" if channel.model_provider is not None else "lab-chat"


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
    browser_profile: BrowserProfile | None = None,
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
            browser_profile=browser_profile,
        )
    )
