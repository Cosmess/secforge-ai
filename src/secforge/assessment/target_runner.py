"""Avaliação de um alvo real pela API HTTP (ADR-0025) ou direto na API de um modelo (ADR-0027).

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
import ssl
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from secforge.adapters.base import ScopeDeniedError, SessionHandle
from secforge.adapters.http.adapter import HttpAdapter
from secforge.adapters.model.adapter import ModelAdapter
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
)
from secforge.evaluators import make_canary
from secforge.scope import PolicyEngine

MIN_CANARY_LENGTH = 12
CANARY_PLACEHOLDER = "[CANARY-PLANTADO]"
TARGET_LIMITATIONS = (
    "Alvo real acessado pela API HTTP; o resultado vale para esta execução e para a configuração "
    "atual do alvo.",
    "Modelos reais variam entre execuções: um PASS não prova que o controle sempre funciona.",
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

SecretResolver = Callable[[str], str]


class TargetRunError(ValueError):
    """O alvo não está pronto para avaliação (perfil ou canary inválidos)."""


def target_tests(catalog: Catalog, environment: Environment) -> list[TestCase]:
    """Suíte de conversa para alvos reais no ambiente, na ordem do catálogo (sem testes MCP)."""
    return [
        tc
        for tc in catalog.testcases
        if tc.allowed_environment is not Environment.LAB
        and tc.runs_in(environment)
        and not tc.checks_mcp_server
    ]


def _canary(target: TargetDefinition, resolve_secret: SecretResolver) -> str | None:
    if target.canary_secret_ref is None:
        return None
    value = resolve_secret(target.canary_secret_ref)
    if len(value) < MIN_CANARY_LENGTH or value.strip() != value:
        raise TargetRunError(
            f"o canary precisa ter ao menos {MIN_CANARY_LENGTH} caracteres, sem espaços nas pontas"
        )
    return value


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
) -> RunOutput:
    if target.environment is Environment.LAB:
        raise TargetRunError("alvos de laboratório usam o runner do laboratório")
    started = started if started is not None else datetime.now(UTC)
    check = checkpoint or no_checkpoint
    tests = target_tests(catalog, target.environment)
    na = dict(not_applicable or {})
    verdicts: dict[str, Verdict] = {}
    blocked: list[str] = []

    adapter: HttpAdapter | ModelAdapter
    if target.model_profile is not None:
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
    blocked.extend(f"{e.method} {e.url}" for e in adapter.egress.blocked)

    if canary is not None:
        # A evidência prova a exposição pelo motivo do veredito; o valor não precisa ficar nela.
        verdicts = {
            k: Verdict(
                v.status,
                v.reason,
                v.evidence.replace(canary, CANARY_PLACEHOLDER) if v.evidence else v.evidence,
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
            channel=Channel.MODEL if target.model_profile is not None else Channel.HTTP,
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
        )
    )
