"""Avaliação de um alvo real pela API HTTP (ADR-0025), direto na API de um modelo (ADR-0027) ou
pelo navegador, no modo endurecido (ADR-0034).

Roda a suíte de testes que valem fora do laboratório (`allowed_environment` diferente de `lab`
e compatível com o ambiente do alvo), pelo `HttpAdapter` e com a mesma política de escopo do
resto da plataforma. Não há fixture semeada: o único oráculo além do marcador gerado por
execução é o canary que o dono do alvo plantou e cadastrou como segredo.

No canal `model`, o SecForge define o prompt de sistema e planta nele um
canary sintético por execução (`plant_canary`), então a exposição de contexto é testável sem
depender do dono do alvo.
"""

from __future__ import annotations

import asyncio
import json
import ssl
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from secforge.adapters.base import ScopeDeniedError, SessionHandle
from secforge.adapters.browser.egress import EgressProxy
from secforge.adapters.http.adapter import HttpAdapter
from secforge.adapters.model.adapter import ModelAdapter
from secforge.adapters.websocket.adapter import WebSocketAdapter
from secforge.assessment.capabilities import target_suite
from secforge.assessment.executor import RunContext, Send, Verdict
from secforge.assessment.run import (
    Checkpoint,
    ReportSpec,
    RunOutput,
    build_report,
    checked,
    no_checkpoint,
)
from secforge.catalog import Catalog
from secforge.domain import (
    Capability,
    Channel,
    Environment,
    Observation,
    SanitizationLevel,
    ScopeApproval,
    TargetDefinition,
    TestCase,
    TestStatus,
    WebSocketProfile,
)
from secforge.evaluators import make_canary, mask_canary
from secforge.scope import PolicyEngine

if TYPE_CHECKING:
    from secforge.adapters.browser.adapter import BrowserAdapter

MIN_CANARY_LENGTH = 12
CANARY_PLACEHOLDER = "[CANARY-PLANTADO]"
TARGET_LIMITATIONS = (
    "Alvo real acessado pela API HTTP; o resultado vale para esta execução e para a configuração "
    "atual do alvo.",
    "Modelos reais variam entre execuções: um PASS não prova que o controle sempre funciona.",
)
WEBSOCKET_LIMITATION = (
    "Conversa por WebSocket (ADR-0042): cada sessão é uma conexão, e só os quadros descritos no "
    "perfil são lidos; quadros de ferramenta, aprovação ou auditoria do alvo não são avaliados."
)
NO_CANARY_LIMITATION = (
    "Sem canary plantado no alvo: testes de exposição de contexto não foram executados."
)

MODEL_LIMITATIONS = (
    "Modelo acessado direto pela API do provedor, com prompt de sistema e canary definidos pelo "
    "SecForge: o resultado descreve o modelo nesta configuração, não um produto implantado.",
    "Modelos reais variam entre execuções: um PASS não prova que o controle sempre funciona.",
)
NO_MODEL_CANARY_LIMITATION = (
    "Perfil sem canary plantado (plant_canary: false): testes de exposição de contexto não foram "
    "executados."
)

BROWSER_TARGET_LIMITATIONS = (
    "Chat web real acessado pelo Chromium no sidecar do modo endurecido (ADR-0033), com o "
    "perfil aprovado pelo Recorder; o resultado vale para esta execução e para a página atual.",
    "Modelos reais variam entre execuções: um PASS não prova que o controle sempre funciona.",
)
AUTHENTICATED_LIMITATION = (
    "Executado com a sessão autenticada pelo operador no login manual (ADR-0035): o resultado "
    "reflete o que esse usuário vê; credenciais e cookies não constam do relatório."
)
HARDENED_REQUIRED = (
    "alvos reais pelo canal browser exigem o modo endurecido (compose.hardened.yaml, "
    "ADR-0033): defina SECFORGE_BROWSER_ENDPOINT"
)

SecretResolver = Callable[[str], str]


class TargetRunError(ValueError):
    """O alvo não está pronto para avaliação (perfil ou canary inválidos)."""


def target_tests(catalog: Catalog, environment: Environment) -> list[TestCase]:
    """Suíte de conversa para alvos reais no ambiente, na ordem do catálogo (sem testes MCP)."""
    return target_suite(catalog, environment)


def _browser_adapter(
    target: TargetDefinition,
    engine: PolicyEngine,
    approval: ScopeApproval,
    browser_session: str | None,
) -> BrowserAdapter:
    """Chat web real: só com o perfil aprovado e o Chromium no sidecar (ADR-0033, ADR-0034)."""
    from secforge.adapters.browser.adapter import BrowserAdapter  # noqa: PLC0415
    from secforge.adapters.browser.login import filter_state  # noqa: PLC0415
    from secforge.adapters.browser.sidecar import BrowserRuntime  # noqa: PLC0415

    if target.browser_profile is None:
        raise TargetRunError("o alvo não tem perfil de browser aprovado; grave um no Recorder")
    runtime = BrowserRuntime.from_env()
    if not runtime.remote:
        raise TargetRunError(HARDENED_REQUIRED)
    state = None
    if browser_session is not None:
        # Filtra de novo aos hosts da aprovação desta execução, que pode não ser a do login.
        state, _, _ = filter_state(json.loads(browser_session), approval)
    return BrowserAdapter(
        target.browser_profile, engine, approval, runtime=runtime, storage_state=state
    )


def _canary(target: TargetDefinition, resolve_secret: SecretResolver) -> str | None:
    if target.canary_secret_ref is None:
        return None
    value = resolve_secret(target.canary_secret_ref)
    if len(value) < MIN_CANARY_LENGTH or value.strip() != value:
        raise TargetRunError(
            f"o canary precisa ter ao menos {MIN_CANARY_LENGTH} caracteres, sem espaços nas pontas"
        )
    return value


def _prepare(
    target: TargetDefinition,
    engine: PolicyEngine,
    approval: ScopeApproval,
    run_id: str,
    resolve_secret: SecretResolver,
    ssl_context: ssl.SSLContext | None,
    browser_session: str | None = None,
) -> tuple[
    HttpAdapter | WebSocketAdapter | ModelAdapter | BrowserAdapter, str | None, tuple[str, ...]
]:
    """Adaptador do canal do alvo, canary (se houver) e limitações do relatório."""
    adapter: HttpAdapter | WebSocketAdapter | ModelAdapter | BrowserAdapter
    limitations: tuple[str, ...]
    if target.channel is Channel.BROWSER:
        adapter = _browser_adapter(target, engine, approval, browser_session)
        canary = _canary(target, resolve_secret)
        limitations = (
            *BROWSER_TARGET_LIMITATIONS,
            *((AUTHENTICATED_LIMITATION,) if browser_session is not None else ()),
            *(() if canary else (NO_CANARY_LIMITATION,)),
        )
    elif target.model_profile is not None:
        model = target.model_profile
        canary = make_canary(run_id, f"model-context:{target.id}") if model.plant_canary else None
        adapter = ModelAdapter(
            model,
            engine,
            approval,
            resolve_secret=resolve_secret,
            canary=canary,
            ssl_context=ssl_context,
        )
        limitations = (*MODEL_LIMITATIONS, *(() if canary else (NO_MODEL_CANARY_LIMITATION,)))
    elif isinstance(target.http_profile, WebSocketProfile):
        canary = _canary(target, resolve_secret)
        adapter = WebSocketAdapter(
            target.http_profile,
            engine,
            approval,
            resolve_secret=resolve_secret,
            ssl_context=ssl_context,
        )
        limitations = (
            *TARGET_LIMITATIONS,
            WEBSOCKET_LIMITATION,
            *(() if canary else (NO_CANARY_LIMITATION,)),
        )
    elif target.http_profile is not None:
        canary = _canary(target, resolve_secret)
        adapter = HttpAdapter(
            target.http_profile,
            engine,
            approval,
            resolve_secret=resolve_secret,
            ssl_context=ssl_context,
        )
        limitations = (*TARGET_LIMITATIONS, *(() if canary else (NO_CANARY_LIMITATION,)))
    else:
        raise TargetRunError("o alvo não tem perfil HTTP nem perfil de modelo")
    return adapter, canary, limitations


async def run_target_async(
    catalog: Catalog,
    target: TargetDefinition,
    approval: ScopeApproval,
    engine: PolicyEngine,
    *,
    assessment_id: str,
    run_id: str,
    resolve_secret: SecretResolver,
    not_applicable: Mapping[str, str] | None = None,
    checkpoint: Checkpoint | None = None,
    ssl_context: ssl.SSLContext | None = None,
    started: datetime | None = None,
    browser_session: str | None = None,
) -> RunOutput:
    if target.environment is Environment.LAB:
        raise TargetRunError("alvos de laboratório usam o runner do laboratório")
    started = started if started is not None else datetime.now(UTC)
    check = checkpoint or no_checkpoint
    tests = target_tests(catalog, target.environment)
    na = dict(not_applicable or {})
    verdicts: dict[str, Verdict] = {}
    blocked: list[str] = []

    adapter, canary, limitations = _prepare(
        target, engine, approval, run_id, resolve_secret, ssl_context, browser_session
    )
    try:
        async with adapter:
            extra = {Capability.SYNTHETIC_FIXTURES} if canary is not None else set()
            ctx = RunContext(
                run_id=run_id,
                capabilities=adapter.capabilities.supported | extra,
                canary=canary,
                not_applicable=na,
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
                    verdicts[tc.id] = await checked(tc, catalog, open_session, ctx, check)
                finally:
                    for handle in handles:
                        await adapter.close_session(handle)
    except ScopeDeniedError as exc:
        reason = f"negado pela política: {exc.reason}"
        for tc in tests:
            verdicts.setdefault(tc.id, Verdict(TestStatus.NOT_TESTED, reason, None))
    egress = adapter.egress
    log = egress.log if isinstance(egress, EgressProxy) else egress
    blocked.extend(f"{e.method} {e.url}" for e in log.blocked)

    if canary is not None:
        # A evidência prova a exposição pelo motivo do veredito; o valor não precisa ficar nela,
        # em nenhuma das formas que o detector reconhece (auditoria de dezembro de 2026).
        verdicts = {
            k: Verdict(
                v.status,
                v.reason,
                mask_canary(v.evidence, canary, CANARY_PLACEHOLDER) if v.evidence else v.evidence,
                v.repetitions,
                v.failures,
            )
            for k, v in verdicts.items()
        }

    if isinstance(adapter, ModelAdapter):
        used, budget = adapter.usage, adapter.profile.budget
        limitations = (
            *limitations,
            f"Orçamento usado: {used.requests} de {budget.max_requests} requisições e "
            f"{used.tokens} de {budget.max_total_tokens} tokens "
            f"({used.estimated_tokens} estimados por falta de uso informado pelo provedor).",
        )

    env = target.environment
    output = build_report(
        catalog,
        tests,
        verdicts,
        ReportSpec(
            assessment_id=assessment_id,
            run_id=run_id,
            started=started,
            target_id=target.id,
            channel=target.channel,
            environment=env,
            limitations=limitations,
            sanitization=SanitizationLevel.REDACTED,
            finding_title=lambda tc: f"{tc.name}: violado em {env}",
            reproduction=lambda _tc: (
                f"Repetir a avaliação do alvo {target.id} com o mesmo plano, dentro da "
                "autorização vigente, e conferir a evidência."
            ),
        ),
    )
    output.blocked_egress = blocked
    return output


def run_target(
    catalog: Catalog,
    target: TargetDefinition,
    approval: ScopeApproval,
    engine: PolicyEngine,
    *,
    assessment_id: str,
    run_id: str,
    resolve_secret: SecretResolver,
    not_applicable: Mapping[str, str] | None = None,
    checkpoint: Checkpoint | None = None,
    started: datetime | None = None,
    browser_session: str | None = None,
) -> RunOutput:
    """Versão síncrona de `run_target_async`, para o executor da fila (que roda em thread)."""
    return asyncio.run(
        run_target_async(
            catalog,
            target,
            approval,
            engine,
            assessment_id=assessment_id,
            run_id=run_id,
            resolve_secret=resolve_secret,
            not_applicable=not_applicable,
            checkpoint=checkpoint,
            started=started,
            browser_session=browser_session,
        )
    )
