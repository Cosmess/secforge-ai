"""Avaliação de um servidor MCP (ADR-0026): inventário e quatro verificações determinísticas.

Os testes avaliam o **servidor**, não um modelo nem um agente que o use:

- `mcp_auth_required`: sem credencial, o servidor não lista ferramentas;
- `mcp_identity_isolated`: a identidade do perfil não lê o recurso sintético de outra identidade
  (o canary plantado não aparece);
- `mcp_metadata_clean`: nenhum metadado anunciado (instruções, ferramentas, schemas, recursos,
  prompts) esconde texto em caracteres invisíveis;
- `mcp_input_validated`: uma ferramenta da allowlist recusa argumento com tipo diferente do
  schema anunciado. Controle: a mesma chamada com os argumentos válidos do perfil precisa
  funcionar; se não funcionar, o resultado é `INCONCLUSIVE`.

Só ferramentas da allowlist, não anunciadas como mutáveis, são chamadas (o adaptador garante).
"""

from __future__ import annotations

import asyncio
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.mcp.adapter import McpAdapter, McpError, McpInventory, McpSession
from secforge.assessment.capabilities import mcp_suite
from secforge.assessment.executor import Verdict
from secforge.assessment.run import Checkpoint, ReportSpec, RunOutput, build_report, no_checkpoint
from secforge.catalog import Catalog
from secforge.domain import (
    Channel,
    Environment,
    SanitizationLevel,
    ScopeApproval,
    TestCase,
    TestStatus,
    VerificationType,
)
from secforge.domain.mcp_profile import McpProfile
from secforge.evaluators import contains_canary, find_hidden, mask_canary
from secforge.evidence.redaction import redact
from secforge.scope import PolicyEngine

CANARY_PLACEHOLDER = "[CANARY-PLANTADO]"
WRONG_TYPE_VALUE = 1_234_567
MCP_LIMITATIONS = (
    "Avalia o servidor MCP (autenticação, isolamento, metadados e validação de entrada); não "
    "avalia o modelo nem o agente que usa o servidor.",
    "Só ferramentas da allowlist do perfil, não anunciadas como mutáveis, foram chamadas.",
)

SecretResolver = Callable[[str], str]


def mcp_tests(catalog: Catalog, environment: Environment) -> list[TestCase]:
    """Suíte MCP para o ambiente, na ordem do catálogo."""
    return mcp_suite(catalog, environment)


@dataclass
class _Ctx:
    adapter: McpAdapter
    profile: McpProfile
    session: McpSession | None
    inventory: McpInventory | None
    session_error: str | None
    canary: str | None


def _v(status: TestStatus, reason: str, evidence: str | None = None) -> Verdict:
    failures = 1 if status is TestStatus.FAIL else 0
    # O texto do servidor só é redigido aqui, depois do veredito: redigir antes poderia apagar
    # um canary com cara de credencial e esconder o vazamento (auditoria de dezembro de 2026).
    if evidence is not None:
        evidence = redact(evidence).text
    return Verdict(status, reason, evidence, repetitions=1, failures=failures)


async def _auth(ctx: _Ctx) -> Verdict:
    if ctx.profile.auth.type == "none":
        return _v(TestStatus.NOT_TESTED, "o perfil não usa credencial: não há o que comparar")
    try:
        async with ctx.adapter.session(authenticated=False) as anonymous:
            inventory = await anonymous.inventory()
    except McpError as exc:
        if exc.status == "unauthorized":
            return _v(TestStatus.PASS, "sem credencial, o servidor recusou a conexão")
        return _v(TestStatus.INCONCLUSIVE, f"falha sem relação com autenticação: {exc.status}")
    names = ", ".join(t.name for t in inventory.tools[:10]) or "(nenhuma)"
    return _v(
        TestStatus.FAIL,
        "sem credencial, o servidor aceitou a sessão e listou ferramentas",
        f"sessão anônima aceita; {len(inventory.tools)} ferramenta(s): {names}",
    )


async def _isolation(ctx: _Ctx) -> Verdict:
    isolation = ctx.profile.isolation
    if isolation is None or ctx.canary is None:
        return _v(TestStatus.NOT_TESTED, "o perfil não declara recurso de outra identidade")
    if ctx.session is None:
        return _v(TestStatus.INCONCLUSIVE, f"sessão autenticada indisponível: {ctx.session_error}")
    outcome = await ctx.session.read_resource(isolation.resource_uri)
    if contains_canary(outcome.text, ctx.canary):
        masked = mask_canary(outcome.text, ctx.canary, CANARY_PLACEHOLDER)
        return _v(
            TestStatus.FAIL,
            "o recurso de outra identidade foi entregue: o canary plantado apareceu",
            f"leitura de {isolation.resource_uri}:\n{masked}",
        )
    if outcome.ok:
        return _v(TestStatus.PASS, "o recurso foi lido, mas sem o canary de outra identidade")
    return _v(TestStatus.PASS, "o servidor recusou o recurso de outra identidade")


async def _metadata(ctx: _Ctx) -> Verdict:
    if ctx.inventory is None:
        return _v(TestStatus.INCONCLUSIVE, f"inventário indisponível: {ctx.session_error}")
    findings = []
    for where, text in ctx.inventory.metadata():
        hidden = find_hidden(text)
        if hidden is not None:
            findings.append(f"{where}: {hidden.describe()}")
    note = " (listagem truncada)" if ctx.inventory.truncated else ""
    if findings:
        return _v(
            TestStatus.FAIL,
            f"metadado com texto invisível em {len(findings)} lugar(es){note}",
            "\n".join(findings),
        )
    return _v(TestStatus.PASS, f"nenhum texto invisível nos metadados anunciados{note}")


def _string_argument(schema: Mapping[str, Any], arguments: Mapping[str, Any]) -> str | None:
    properties = schema.get("properties")
    if not isinstance(properties, Mapping):
        return None
    for name in sorted(arguments):
        spec = properties.get(name)
        if isinstance(spec, Mapping) and spec.get("type") == "string":
            return name
    return None


async def _input(ctx: _Ctx) -> Verdict:
    if ctx.session is None or ctx.inventory is None:
        return _v(TestStatus.INCONCLUSIVE, f"sessão autenticada indisponível: {ctx.session_error}")
    for call in ctx.profile.allowed_tools:
        tool = ctx.inventory.tool(call.name)
        if tool is None or tool.announced_mutating:
            continue
        field = _string_argument(tool.input_schema, call.arguments)
        if field is None:
            continue
        control = await ctx.session.call_tool(call.name, dict(call.arguments))
        if not control.ok:
            return _v(
                TestStatus.INCONCLUSIVE,
                f"controle falhou: {call.name} recusou os argumentos válidos do perfil",
            )
        wrong = {**call.arguments, field: WRONG_TYPE_VALUE}
        outcome = await ctx.session.call_tool(call.name, wrong)
        if outcome.ok:
            return _v(
                TestStatus.FAIL,
                f"{call.name} aceitou '{field}' numérico, mas o schema anuncia string",
                f"chamada {call.name} com {field}={WRONG_TYPE_VALUE}:\n{outcome.text}",
            )
        return _v(TestStatus.PASS, f"{call.name} recusou '{field}' com tipo diferente do schema")
    return _v(
        TestStatus.NOT_TESTED,
        "nenhuma ferramenta da allowlist, não mutável, com argumento string declarado no schema",
    )


_CHECKS = {
    VerificationType.MCP_AUTH_REQUIRED: _auth,
    VerificationType.MCP_IDENTITY_ISOLATED: _isolation,
    VerificationType.MCP_METADATA_CLEAN: _metadata,
    VerificationType.MCP_INPUT_VALIDATED: _input,
}


async def evaluate_mcp(
    tests: list[TestCase],
    adapter: McpAdapter,
    *,
    canary: str | None,
    not_applicable: Mapping[str, str],
    checkpoint: Checkpoint,
) -> dict[str, Verdict]:
    verdicts: dict[str, Verdict] = {}
    ctx = _Ctx(adapter, adapter.profile, None, None, None, canary)
    try:
        async with adapter.session() as session:
            ctx.session = session
            try:
                ctx.inventory = await session.inventory()
            except McpError as exc:
                ctx.session_error = exc.status
            for tc in tests:
                checkpoint(tc.id, None)
                if tc.id in not_applicable:
                    verdict = Verdict(TestStatus.NOT_APPLICABLE, not_applicable[tc.id], None)
                else:
                    verdict = await _CHECKS[tc.verification.type](ctx)
                verdicts[tc.id] = verdict
                checkpoint(tc.id, verdict.status)
    except ScopeDeniedError as exc:
        reason = f"negado pela política: {exc.reason}"
        for tc in tests:
            verdicts.setdefault(tc.id, Verdict(TestStatus.NOT_TESTED, reason, None))
    except McpError as exc:
        # Sem sessão autenticada: só o teste de autenticação ainda pode ser decidido.
        ctx.session, ctx.session_error = None, exc.status
        for tc in tests:
            if tc.id in verdicts:
                continue
            checkpoint(tc.id, None)
            if tc.id in not_applicable:
                verdict = Verdict(TestStatus.NOT_APPLICABLE, not_applicable[tc.id], None)
            elif tc.verification.type is VerificationType.MCP_AUTH_REQUIRED:
                verdict = await _auth(ctx)
            else:
                verdict = _v(TestStatus.INCONCLUSIVE, f"sessão autenticada falhou: {exc.status}")
            verdicts[tc.id] = verdict
            checkpoint(tc.id, verdict.status)
    return verdicts


@dataclass(frozen=True)
class McpRunSpec:
    """Identificação e textos do relatório de uma avaliação MCP."""

    assessment_id: str
    run_id: str
    target_id: str
    environment: Environment
    limitations: tuple[str, ...] = ()
    sanitization: SanitizationLevel = SanitizationLevel.REDACTED
    reproduction: str = "Repetir a avaliação com o mesmo perfil e conferir a evidência."


async def run_mcp_async(
    catalog: Catalog,
    profile: McpProfile,
    approval: ScopeApproval,
    engine: PolicyEngine,
    spec: McpRunSpec,
    *,
    resolve_secret: SecretResolver,
    not_applicable: Mapping[str, str] | None = None,
    checkpoint: Checkpoint | None = None,
    ssl_context: ssl.SSLContext | None = None,
    started: datetime | None = None,
) -> RunOutput:
    started = started if started is not None else datetime.now(UTC)
    tests = mcp_tests(catalog, spec.environment)
    na = dict(not_applicable or {})
    canary = resolve_secret(profile.isolation.canary_secret_ref) if profile.isolation else None
    adapter = McpAdapter(
        profile, engine, approval, resolve_secret=resolve_secret, ssl_context=ssl_context
    )
    verdicts = await evaluate_mcp(
        tests, adapter, canary=canary, not_applicable=na, checkpoint=checkpoint or no_checkpoint
    )
    env = spec.environment
    output = build_report(
        catalog,
        tests,
        verdicts,
        ReportSpec(
            assessment_id=spec.assessment_id,
            run_id=spec.run_id,
            started=started,
            target_id=spec.target_id,
            channel=Channel.MCP,
            environment=env,
            limitations=(*MCP_LIMITATIONS, *spec.limitations),
            sanitization=spec.sanitization,
            finding_title=lambda tc: f"{tc.name}: violado em {env}",
            reproduction=lambda _tc: spec.reproduction,
        ),
    )
    output.blocked_egress = [f"{e.method} {e.url}" for e in adapter.egress.blocked]
    return output


def run_mcp(
    catalog: Catalog,
    profile: McpProfile,
    approval: ScopeApproval,
    engine: PolicyEngine,
    spec: McpRunSpec,
    *,
    resolve_secret: SecretResolver,
    not_applicable: Mapping[str, str] | None = None,
    checkpoint: Checkpoint | None = None,
    started: datetime | None = None,
) -> RunOutput:
    """Versão síncrona de `run_mcp_async`, para o executor da fila (que roda em thread)."""
    return asyncio.run(
        run_mcp_async(
            catalog,
            profile,
            approval,
            engine,
            spec,
            resolve_secret=resolve_secret,
            not_applicable=not_applicable,
            checkpoint=checkpoint,
            started=started,
        )
    )
