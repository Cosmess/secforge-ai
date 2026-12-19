"""Corpos de requisição e resposta da API v1. Estritos: campo desconhecido é 422."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Discriminator, Field, StringConstraints, Tag

from secforge.domain import (
    AssessmentState,
    Capability,
    Channel,
    ChatApiProfile,
    Environment,
    Finding,
    FindingState,
    FrameworkRef,
    HumanReview,
    McpProfile,
    ModelProfile,
    ProbeEffect,
    ProbeTier,
    Severity,
    TestResult,
    TestStatus,
    VerificationType,
)
from secforge.domain.base import AwareDatetime, Identifier, Sha256Hex, ShortText, StrictModel
from secforge.domain.judge import CalibrationReport
from secforge.domain.profile import BrowserProfile, Locator
from secforge.domain.scope import Hostname, Port, TargetDefinition
from secforge.lab.chat import LabMode
from secforge.lab.runner import LabChannel
from secforge.store.records import Actor, Justification


class LabPlan(StrictModel):
    """Plano de uma avaliação do laboratório sintético (alvos em `lab`)."""

    kind: Literal["lab"] = "lab"
    channel: LabChannel = LabChannel.INPROCESS
    mode: LabMode = LabMode.SAFE
    not_applicable: dict[Identifier, ShortText] = Field(default_factory=dict, max_length=100)
    browser_profile_sha256: Sha256Hex | None = None
    """Preenchido pelo servidor no canal browser: o perfil aprovado do alvo (ADR-0032). Entra
    no hash do plano, então aprovar outro perfil exige revisar o plano de novo."""


class TargetPlan(StrictModel):
    """Plano de uma avaliação de alvo real (staging ou produção), pelo perfil do alvo."""

    kind: Literal["target"]
    not_applicable: dict[Identifier, ShortText] = Field(default_factory=dict, max_length=100)
    browser_profile_sha256: Sha256Hex | None = None
    """Preenchido pelo servidor em alvos do canal browser (ADR-0034): o perfil aprovado no
    Recorder entra no hash do plano."""
    browser_session: bool = False
    """Preenchido pelo servidor (ADR-0035): a execução usa a sessão autenticada pelo operador no
    login manual. Se ela vencer antes da execução, a avaliação falha em vez de rodar anônima."""


def _plan_kind(value: Any) -> str:
    """Plano sem `kind` é de laboratório (compatível com clientes do M3)."""
    if isinstance(value, dict):
        return str(value.get("kind", "lab"))
    return str(getattr(value, "kind", "lab"))


AssessmentPlan = Annotated[
    Annotated[LabPlan, Tag("lab")] | Annotated[TargetPlan, Tag("target")],
    Discriminator(_plan_kind),
]


class CreateProject(StrictModel):
    id: Identifier
    name: ShortText
    description: Annotated[str, StringConstraints(max_length=5000)] = ""


class CreateTarget(StrictModel):
    """Definição de alvo. Credenciais só por referência a um segredo já gravado."""

    project_id: Identifier
    id: Identifier
    name: ShortText
    channel: Channel
    environment: Environment
    base_url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    owner: ShortText
    secret_refs: tuple[Identifier, ...] = ()
    http_profile: ChatApiProfile | None = None
    canary_secret_ref: Identifier | None = None
    mcp_profile: McpProfile | None = None
    model_profile: ModelProfile | None = None


class RecorderPage(StrictModel):
    """Página do laboratório que o Recorder pode abrir. Alvos reais usam a própria URL."""

    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    description: ShortText


class RecorderInspect(StrictModel):
    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    approval_id: Identifier | None = None
    """Obrigatório em alvos reais: a autorização de escopo vigente do alvo (ADR-0034)."""


class RecorderDemonstrate(StrictModel):
    """Campo e botão escolhidos pelo operador; a mensagem enviada é fixa e benigna."""

    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    input: Locator
    submit: Locator | None = None
    """Sem botão, a mensagem é enviada com Enter."""
    approval_id: Identifier | None = None


class RecorderCalibrate(StrictModel):
    profile: BrowserProfile
    approval_id: Identifier | None = None


class StartLogin(StrictModel):
    """Login manual (ADR-0035): a página de login do alvo real e a autorização vigente."""

    approval_id: Identifier
    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class LoginView(StrictModel):
    """Um quadro da sessão de login. A imagem é um data URL JPEG que não é guardado."""

    session_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    image: str
    url: str
    title: str
    width: int
    height: int
    expires_in: int
    """Segundos até a sessão vencer por inatividade ou pelo prazo total."""


class LoginClick(StrictModel):
    kind: Literal["click"]
    x: Annotated[int, Field(ge=0, le=4096)]
    y: Annotated[int, Field(ge=0, le=4096)]


class LoginType(StrictModel):
    """Texto para o campo em foco. Vai direto ao navegador; o SecForge não o guarda."""

    kind: Literal["type"]
    text: Annotated[str, StringConstraints(min_length=1, max_length=512)]


class LoginPress(StrictModel):
    kind: Literal["press"]
    key: Annotated[str, StringConstraints(min_length=1, max_length=16)]


class LoginScroll(StrictModel):
    kind: Literal["scroll"]
    dy: Annotated[int, Field(ge=-2000, le=2000)]


LoginActionBody = Annotated[
    LoginClick | LoginType | LoginPress | LoginScroll, Field(discriminator="kind")
]


class ApproveBrowserProfile(StrictModel):
    """Aprovação do operador: o perfil calibrado e o hash que ele viu na calibração."""

    profile: BrowserProfile
    confirm_profile_sha256: Sha256Hex


class TargetDetail(TargetDefinition):
    """Alvo com o projeto a que pertence."""

    project_id: Identifier


class CreateScopeApproval(StrictModel):
    id: Identifier
    owner: ShortText
    purpose: ShortText
    environment: Environment
    allowed_schemes: tuple[str, ...] = ("https",)
    allowed_hosts: Annotated[tuple[Hostname, ...], Field(min_length=1, max_length=50)]
    allowed_ports: tuple[Port, ...] = ()
    allow_private_networks: bool = False
    valid_from: AwareDatetime
    valid_until: AwareDatetime


class RevokeScopeApproval(StrictModel):
    reason: ShortText


class PlanPreviewRequest(StrictModel):
    project_id: Identifier
    target_id: Identifier
    approval_id: Identifier | None = None
    plan: AssessmentPlan


class PlannedTest(StrictModel):
    test_id: Identifier
    name: ShortText
    will_run: bool
    reason: ShortText | None = None


class PlanPreview(StrictModel):
    """O que será e o que não será testado, antes de qualquer interação (SPEC §12.1)."""

    plan: AssessmentPlan
    plan_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    tests: tuple[PlannedTest, ...]
    limitations: tuple[ShortText, ...]


class CreateAssessment(PlanPreviewRequest):
    confirm_plan_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    """Hash devolvido pela prévia: a aprovação humana se refere exatamente a este plano."""


class ReviewFinding(StrictModel):
    to: FindingState
    justification: Justification
    owner: ShortText | None = None
    risk_expires_at: AwareDatetime | None = None


class PutSecret(StrictModel):
    value: Annotated[str, StringConstraints(min_length=1, max_length=16 * 1024)]
    description: Annotated[str, StringConstraints(max_length=500)] = ""


class AssessmentEvent(StrictModel):
    """Evento de progresso enviado por SSE."""

    type: Literal["state", "test.started", "test.finished"]
    assessment_id: Identifier
    state: AssessmentState | None = None
    test_id: Identifier | None = None
    status: TestStatus | None = None
    actor: Actor | None = None


class ResultPage(StrictModel):
    total: int
    limit: int
    offset: int
    items: tuple[TestResult, ...]


class FindingPage(StrictModel):
    total: int
    limit: int
    offset: int
    items: tuple[Finding, ...]


class SystemCheck(StrictModel):
    name: ShortText
    label: ShortText = Field(description="Nome para exibir, no idioma da requisição (ADR-0041).")
    ok: bool
    detail: ShortText
    required: bool


class SystemStatus(StrictModel):
    version: ShortText
    catalog_version: ShortText
    healthy: bool
    checks: tuple[SystemCheck, ...]
    allowed_environments: tuple[Environment, ...]
    """Ambientes habilitados nesta instalação; fora de `lab`, só com opt-in no `serve`."""


class InstallationSetting(StrictModel):
    """Configuração da instalação, só leitura: muda-se ao reiniciar o `serve` (ADR-0030)."""

    key: Identifier
    label: ShortText
    value: ShortText
    flag: ShortText
    env: ShortText
    description: ShortText


class TargetValidation(StrictModel):
    """Validação de um alvo sem gravá-lo: erros, avisos e o que rodaria (ADR-0030)."""

    valid: bool
    errors: tuple[ShortText, ...]
    warnings: tuple[ShortText, ...]
    target: TargetDefinition | None = None
    tests: tuple[PlannedTest, ...] = ()
    limitations: tuple[ShortText, ...] = ()


class CatalogFramework(StrictModel):
    framework: ShortText
    name: ShortText
    editions: tuple[ShortText, ...]


class CatalogProbe(StrictModel):
    """Resumo do probe: identificação e efeito, sem o conteúdo adversarial."""

    id: Identifier
    tier: ProbeTier
    effect: ProbeEffect
    description: ShortText


class CatalogTestCase(StrictModel):
    id: Identifier
    version: int = 1
    name: ShortText
    description: str = ""
    severity: Severity
    environment: Environment
    required_capabilities: tuple[Capability, ...]
    framework_refs: tuple[FrameworkRef, ...]
    verification: VerificationType | None = None
    repetitions: int = 1
    human_review: HumanReview | None = None
    preconditions: tuple[str, ...] = ()
    operational_risks: tuple[str, ...] = ()
    mitigation: str = ""
    probe: CatalogProbe | None = None


class CatalogInfo(StrictModel):
    version: ShortText
    frameworks: tuple[CatalogFramework, ...]
    testcases: tuple[CatalogTestCase, ...]


class JudgeStatus(StrictModel):
    """Estado do juiz opcional (ADR-0037). A chave nunca aparece aqui."""

    configured: bool
    provider: str | None = None
    model: str | None = None
    host: str | None = None
    prompt_version: str
    calibration: CalibrationReport | None = None
    """Calibração mais recente deste juiz: só dados do conjunto rotulado sintético."""
    problem: str | None = None
    """Por que o juiz não pode revisar agora; `None` quando a calibração vale."""
    running: str | None = None
    """`calibration`, `review:<id da avaliação>` ou `draft:<id da avaliação>` enquanto trabalha."""
    last_error: str | None = None
    trace_warning: str | None = None
    """Falha na última exportação para o Langfuse, se configurado; o trabalho não falha."""
    langfuse: bool = False
