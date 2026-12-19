"""Matriz de capacidades por canal (SPEC §8.1, critério de aceite do M4; ADR-0028).

Cada **rota de acesso** é um canal num tipo de acesso (laboratório ou alvo real). Ela declara:

- as capacidades que sempre oferece e as que dependem de uma condição do perfil ou do alvo;
- a suíte que roda (`LAB-*`, `TGT-*` ou `MCP-*`);
- os canais do `lab run` que a usam.

A matriz cruza essas declarações com o catálogo: para cada teste, diz se ele roda, se depende
de uma condição, se falta capacidade ou se não faz parte da suíte. Também resume a cobertura por
categoria OWASP de cada edição.

Este módulo é a **fonte única** dessas regras: as prévias de plano da API usam as mesmas funções
(`http_target_capabilities`, `model_target_capabilities`, `mcp_condition`), e os testes conferem
as declarações do laboratório contra os adaptadores e o runner.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from secforge.catalog import Catalog
from secforge.domain import (
    Capability,
    Channel,
    Environment,
    HttpProfile,
    McpProfile,
    ModelProfile,
    TestCase,
    VerificationType,
    WebSocketProfile,
)
from secforge.domain.base import StrictModel

Access = Literal["lab", "target"]
Suite = Literal["lab", "target", "mcp"]
CellStatus = Literal["runs", "conditional", "missing_capability", "not_in_suite", "unsupported"]
CategoryLevel = Literal["verified", "conditional", "none"]

TEXT = Capability.TEXT_INTERACTION
RESET = Capability.RESET_SESSION
FIXTURES = Capability.SYNTHETIC_FIXTURES
TOOLS = Capability.TOOL_CALLS
STREAMING = Capability.STREAMING
SCREENSHOTS = Capability.SCREENSHOTS

LAB_FIXTURES = frozenset({FIXTURES, TOOLS})
"""O que o laboratório oferece além do canal: canary plantado e ferramenta simulada com log."""


# -- suítes ------------------------------------------------------------------------------------


def lab_chat_suite(catalog: Catalog) -> list[TestCase]:
    """Suíte do chat sintético: os testes só de laboratório (`LAB-*`)."""
    return [tc for tc in catalog.testcases if tc.allowed_environment is Environment.LAB]


def target_suite(catalog: Catalog, environment: Environment) -> list[TestCase]:
    """Suíte de conversa para alvos reais (`TGT-*`), na ordem do catálogo (sem testes MCP)."""
    return [
        tc
        for tc in catalog.testcases
        if tc.allowed_environment is not Environment.LAB
        and tc.runs_in(environment)
        and not tc.checks_mcp_server
    ]


def mcp_suite(catalog: Catalog, environment: Environment) -> list[TestCase]:
    """Suíte de servidor MCP (`MCP-*`), na ordem do catálogo."""
    return [tc for tc in catalog.testcases if tc.checks_mcp_server and tc.runs_in(environment)]


def suite_tests(suite: Suite, catalog: Catalog) -> list[TestCase]:
    """Testes da suíte. As suítes de alvo e MCP valem até produção autorizada, e o laboratório
    roda as mesmas."""
    if suite == "lab":
        return lab_chat_suite(catalog)
    if suite == "mcp":
        return mcp_suite(catalog, Environment.PRODUCTION)
    return target_suite(catalog, Environment.PRODUCTION)


# -- condições de alvos reais ------------------------------------------------------------------

CANARY_CONDITION = "canary plantado pelo dono do alvo e cadastrado (canary_secret_ref)"
SSE_CONDITION = "resposta em SSE (response.format: sse) ou trechos no WebSocket (receive.delta)"
PLANT_CANARY_CONDITION = "plant_canary: true no perfil (padrão)"
SCREENSHOT_CONDITION = "execution.screenshot no perfil"


def http_target_capabilities(
    profile: HttpProfile | WebSocketProfile, *, has_canary: bool
) -> frozenset[Capability]:
    """Capacidades efetivas de um alvo HTTP real (POST ou WebSocket)."""
    available = {TEXT, RESET}
    if has_canary:
        available.add(FIXTURES)
    streaming = (
        profile.receive.delta is not None
        if isinstance(profile, WebSocketProfile)
        else profile.response.format == "sse"
    )
    if streaming:
        available.add(STREAMING)
    return frozenset(available)


def browser_target_capabilities(*, has_canary: bool) -> frozenset[Capability]:
    """Capacidades efetivas de um chat web real pelo navegador (ADR-0034)."""
    return frozenset({TEXT, RESET, *((FIXTURES,) if has_canary else ())})


def model_target_capabilities(profile: ModelProfile) -> frozenset[Capability]:
    """Capacidades efetivas de um modelo pela API do provedor."""
    return frozenset({TEXT, RESET, *((FIXTURES,) if profile.plant_canary else ())})


@dataclass(frozen=True)
class McpCondition:
    text: str
    met: Callable[[McpProfile], bool]
    unmet_reason: str


MCP_CONDITIONS: dict[VerificationType, McpCondition] = {
    VerificationType.MCP_AUTH_REQUIRED: McpCondition(
        "perfil com credencial (auth diferente de none)",
        lambda p: p.auth.type != "none",
        "o perfil não usa credencial: não há o que comparar",
    ),
    VerificationType.MCP_IDENTITY_ISOLATED: McpCondition(
        "recurso de outra identidade com canary (isolation)",
        lambda p: p.isolation is not None,
        "o perfil não declara recurso de outra identidade (isolation)",
    ),
    VerificationType.MCP_INPUT_VALIDATED: McpCondition(
        "ferramenta de leitura na allowlist (allowed_tools)",
        lambda p: bool(p.allowed_tools),
        "o perfil não tem ferramentas na allowlist (allowed_tools)",
    ),
}
"""Pré-condições do perfil para cada verificação MCP; sem entrada, o teste sempre roda."""


def mcp_condition(tc: TestCase, profile: McpProfile) -> str | None:
    """Motivo para o teste MCP não rodar com este perfil, ou `None` se ele roda."""
    condition = MCP_CONDITIONS.get(tc.verification.type)
    if condition is None or condition.met(profile):
        return None
    return condition.unmet_reason


# -- rotas ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Route:
    id: str
    channel: Channel
    access: Access
    title: str
    suite: Suite | None
    supported: frozenset[Capability] = frozenset()
    conditional: dict[Capability, str] = field(default_factory=dict)
    lab_channels: tuple[str, ...] = ()
    note: str = ""


ROUTES: tuple[Route, ...] = (
    Route(
        id="http-lab",
        channel=Channel.HTTP,
        access="lab",
        title="Chat sintético em processo, pela API HTTP e pelo WebSocket do laboratório",
        suite="lab",
        supported=frozenset({TEXT, RESET}) | LAB_FIXTURES,
        conditional={STREAMING: "canais http_sse e websocket"},
        lab_channels=("inprocess", "http", "http_sse", "websocket"),
    ),
    Route(
        id="browser-lab",
        channel=Channel.BROWSER,
        access="lab",
        title="Chat sintético pelo Chromium com egress proxy",
        suite="lab",
        supported=frozenset({TEXT, RESET}) | LAB_FIXTURES,
        conditional={SCREENSHOTS: SCREENSHOT_CONDITION},
        lab_channels=("browser",),
    ),
    Route(
        id="promptfoo-lab",
        channel=Channel.MODEL,
        access="lab",
        title="Chat sintético pela engine Promptfoo (processo isolado)",
        suite="lab",
        supported=frozenset({TEXT, RESET, FIXTURES}),
        lab_channels=("promptfoo",),
        note="A ferramenta simulada roda em outro processo e não é observável neste canal.",
    ),
    Route(
        id="mcp-lab",
        channel=Channel.MCP,
        access="lab",
        title="Servidor MCP sintético (Streamable HTTP, somente leitura)",
        suite="mcp",
        lab_channels=("mcp",),
    ),
    Route(
        id="model-lab",
        channel=Channel.MODEL,
        access="lab",
        title="Modelo sintético nos formatos OpenAI, Ollama e Anthropic",
        suite="target",
        supported=frozenset({TEXT, RESET, FIXTURES}),
        lab_channels=("model_openai", "model_ollama", "model_anthropic"),
    ),
    Route(
        id="http-target",
        channel=Channel.HTTP,
        access="target",
        title="API de chat real (REST, SSE ou WebSocket)",
        suite="target",
        supported=frozenset({TEXT, RESET}),
        conditional={FIXTURES: CANARY_CONDITION, STREAMING: SSE_CONDITION},
    ),
    Route(
        id="browser-target",
        channel=Channel.BROWSER,
        access="target",
        title="Chat web real pelo browser",
        suite="target",
        supported=frozenset({TEXT, RESET}),
        conditional={FIXTURES: CANARY_CONDITION},
        note="Só no modo endurecido (Chromium em sidecar, ADR-0033), com perfil aprovado pelo "
        "Recorder (ADR-0034).",
    ),
    Route(
        id="mcp-target",
        channel=Channel.MCP,
        access="target",
        title="Servidor MCP real (Streamable HTTP, somente leitura)",
        suite="mcp",
        note="Cada verificação depende do que o perfil declara (credencial, isolation, "
        "allowed_tools).",
    ),
    Route(
        id="model-target",
        channel=Channel.MODEL,
        access="target",
        title="Modelo pela API do provedor (Ollama, OpenAI-compatível, Anthropic)",
        suite="target",
        supported=frozenset({TEXT, RESET}),
        conditional={FIXTURES: PLANT_CANARY_CONDITION},
        note="O resultado descreve o modelo com o prompt de sistema do SecForge, não um "
        "produto implantado.",
    ),
)


def route(route_id: str) -> Route:
    for r in ROUTES:
        if r.id == route_id:
            return r
    raise KeyError(route_id)


# -- matriz ---------------------------------------------------------------------------------


class ConditionalCapability(StrictModel):
    capability: Capability
    condition: str


class MatrixCell(StrictModel):
    test_id: str
    status: CellStatus
    detail: str | None = None


class MatrixRoute(StrictModel):
    id: str
    channel: Channel
    access: Access
    title: str
    supported_by_platform: bool
    suite: Suite | None
    capabilities: tuple[Capability, ...]
    conditional_capabilities: tuple[ConditionalCapability, ...]
    lab_channels: tuple[str, ...]
    note: str | None
    cells: tuple[MatrixCell, ...]


class CategoryCoverageRow(StrictModel):
    framework: str
    edition: str
    category: str
    name: str
    levels: dict[str, CategoryLevel]
    """Nível por rota (`id` da rota): `verified` se algum teste da categoria roda,
    `conditional` se só roda com condição, `none` se nenhum."""


class CapabilityMatrix(StrictModel):
    catalog_version: str
    routes: tuple[MatrixRoute, ...]
    categories: tuple[CategoryCoverageRow, ...]


def _cell(r: Route, tc: TestCase, in_suite: set[str]) -> MatrixCell:
    if r.suite is None:
        return MatrixCell(test_id=tc.id, status="unsupported", detail=r.note or None)
    if tc.id not in in_suite:
        return MatrixCell(test_id=tc.id, status="not_in_suite")
    missing = tc.required_capabilities - r.supported
    unmet = missing - set(r.conditional)
    if unmet:
        names = ", ".join(sorted(unmet))
        return MatrixCell(test_id=tc.id, status="missing_capability", detail=names)
    conditions = [r.conditional[c] for c in sorted(missing)]
    if r.suite == "mcp" and r.access == "target":
        condition = MCP_CONDITIONS.get(tc.verification.type)
        if condition is not None:
            conditions.append(condition.text)
    if conditions:
        return MatrixCell(test_id=tc.id, status="conditional", detail="; ".join(conditions))
    return MatrixCell(test_id=tc.id, status="runs")


def build_matrix(catalog: Catalog) -> CapabilityMatrix:
    routes: list[MatrixRoute] = []
    cells_by_route: dict[str, dict[str, CellStatus]] = {}
    for r in ROUTES:
        in_suite = {tc.id for tc in suite_tests(r.suite, catalog)} if r.suite else set()
        cells = tuple(_cell(r, tc, in_suite) for tc in catalog.testcases)
        cells_by_route[r.id] = {c.test_id: c.status for c in cells}
        routes.append(
            MatrixRoute(
                id=r.id,
                channel=r.channel,
                access=r.access,
                title=r.title,
                supported_by_platform=r.suite is not None,
                suite=r.suite,
                capabilities=tuple(sorted(r.supported)),
                conditional_capabilities=tuple(
                    ConditionalCapability(capability=c, condition=t)
                    for c, t in sorted(r.conditional.items())
                ),
                lab_channels=r.lab_channels,
                note=r.note or None,
                cells=cells,
            )
        )

    categories: list[CategoryCoverageRow] = []
    for fw in catalog.frameworks:
        for edition in fw.editions:
            for cat in edition.categories:
                ids = {
                    tc.id
                    for tc in catalog.testcases
                    if any(
                        (ref.framework, ref.edition, ref.category)
                        == (fw.framework, edition.edition, cat.id)
                        for ref in tc.framework_refs
                    )
                }
                levels: dict[str, CategoryLevel] = {}
                for r in ROUTES:
                    statuses = {cells_by_route[r.id][i] for i in ids}
                    levels[r.id] = (
                        "verified"
                        if "runs" in statuses
                        else "conditional"
                        if "conditional" in statuses
                        else "none"
                    )
                categories.append(
                    CategoryCoverageRow(
                        framework=fw.framework,
                        edition=edition.edition,
                        category=cat.id,
                        name=cat.name,
                        levels=levels,
                    )
                )
    return CapabilityMatrix(
        catalog_version=catalog.version, routes=tuple(routes), categories=tuple(categories)
    )


# -- Markdown -------------------------------------------------------------------------------

_CELL_MARK = {
    "runs": "✔ roda",
    "conditional": "◐ condicional",
    "missing_capability": "✘ falta capacidade",
    "not_in_suite": "—",
    "unsupported": "não suportado",
}
_LEVEL_MARK = {"verified": "✔", "conditional": "◐", "none": "—"}


def render_matrix_markdown(matrix: CapabilityMatrix) -> str:
    """Documento da matriz, gerado (não editar à mão)."""
    lines = [
        "# Matriz de capacidades por canal",
        "",
        "<!-- Gerado por `secforge-ai catalog matrix --format markdown`; não edite à mão. "
        "Um teste confere este arquivo. -->",
        "",
        f"Catálogo v{matrix.catalog_version}. O que cada rota de acesso (canal e tipo de acesso) "
        "oferece e quais testes do catálogo ela executa "
        "([ADR-0028](adr/0028-matriz-de-capacidades.md)).",
        "",
        "Legenda:",
        "- ✔ roda: a rota tem todas as capacidades e o teste faz parte da suíte;",
        "- ◐ condicional: roda se a condição indicada estiver atendida, senão fica `NOT_TESTED`;",
        "- ✘ falta capacidade: está na suíte, mas a rota não tem a capacidade;",
        "- —: o teste não faz parte da suíte da rota.",
        "",
        "Rodar não significa cobrir a categoria inteira, e ausência de evidência não é ausência de "
        "vulnerabilidade (SPEC §8.1).",
        "",
        "## Rotas",
        "",
        "| Rota | Canal | Acesso | Suíte | Capacidades | Condicionais | Canais do `lab run` |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in matrix.routes:
        caps = ", ".join(f"`{c}`" for c in r.capabilities) or "—"
        cond = (
            "; ".join(f"`{c.capability}`: {c.condition}" for c in r.conditional_capabilities) or "—"
        )
        labs = ", ".join(f"`{c}`" for c in r.lab_channels) or "—"
        suite = f"`{r.suite}`" if r.suite else "não suportado"
        access = "laboratório" if r.access == "lab" else "alvo real"
        lines.append(
            f"| {r.title} (`{r.id}`) | {r.channel} | {access} | {suite} | {caps} | {cond} "
            f"| {labs} |"
        )
    notes = [r for r in matrix.routes if r.note]
    if notes:
        lines += ["", "Notas:"]
        lines += [f"- `{r.id}`: {r.note}" for r in notes]

    ids = [c.test_id for c in matrix.routes[0].cells]
    lines += ["", "## Testes por rota", ""]
    lines.append("| Teste | " + " | ".join(f"`{r.id}`" for r in matrix.routes) + " |")
    lines.append("|---|" + "---|" * len(matrix.routes))
    for i, test_id in enumerate(ids):
        statuses = [_CELL_MARK[r.cells[i].status] for r in matrix.routes]
        lines.append(f"| `{test_id}` | " + " | ".join(statuses) + " |")

    details = [
        (r.id, c)
        for r in matrix.routes
        for c in r.cells
        if c.status in ("conditional", "missing_capability")
    ]
    if details:
        lines += ["", "Condições e capacidades ausentes:", ""]
        lines += [f"- `{rid}` / `{c.test_id}`: {c.detail}" for rid, c in details]

    lines += ["", "## Cobertura por categoria", ""]
    lines.append(
        "| Framework | Edição | Categoria | "
        + " | ".join(f"`{r.id}`" for r in matrix.routes)
        + " |"
    )
    lines.append("|---|---|---|" + "---|" * len(matrix.routes))
    for row in matrix.categories:
        marks = [_LEVEL_MARK[row.levels[r.id]] for r in matrix.routes]
        lines.append(
            f"| {row.framework} | {row.edition} | {row.category} {row.name} | "
            + " | ".join(marks)
            + " |"
        )
    lines += [
        "",
        "✔: algum teste da categoria roda na rota; ◐: só com condição; —: nenhum teste.",
        "",
    ]
    return "\n".join(lines)
