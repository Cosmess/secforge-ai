"""API REST local `/v1` (SPEC §11.2, ADR-0021).

Camada fina sobre `secforge.store.Store`: valida a entrada, chama o repositório e traduz
erros em status HTTP. Regras de escopo, idempotência, ciclo de vida e triagem ficam no
repositório. Rotas síncronas rodam no threadpool; só o SSE é assíncrono.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import secrets
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import JsonValue, ValidationError

from secforge import __version__
from secforge.api.judge import JudgeService, JudgeUnavailable
from secforge.api.progress import ProgressBus

if TYPE_CHECKING:
    from secforge.adapters.browser.login import LoginFrame, LoginSessions
from secforge.api.schemas import (
    ApproveBrowserProfile,
    CatalogFramework,
    CatalogInfo,
    CatalogProbe,
    CatalogTestCase,
    CreateAssessment,
    CreateProject,
    CreateScopeApproval,
    CreateTarget,
    FindingPage,
    InstallationSetting,
    JudgeStatus,
    LabPlan,
    LoginActionBody,
    LoginView,
    PlannedTest,
    PlanPreview,
    PlanPreviewRequest,
    PutSecret,
    RecorderCalibrate,
    RecorderDemonstrate,
    RecorderInspect,
    RecorderPage,
    ResultPage,
    ReviewFinding,
    RevokeScopeApproval,
    StartLogin,
    SystemCheck,
    SystemStatus,
    TargetDetail,
    TargetPlan,
    TargetValidation,
)
from secforge.api.security import SecurityMiddleware
from secforge.api.worker import AssessmentWorker
from secforge.assessment.capabilities import (
    CapabilityMatrix,
    browser_target_capabilities,
    build_matrix,
    http_target_capabilities,
    mcp_condition,
    model_target_capabilities,
)
from secforge.assessment.history import COMPARABLE_STATES, TargetHistory, build_history
from secforge.assessment.lifecycle import FINAL_STATES, LifecycleError
from secforge.assessment.metrics import InstallationMetrics, build_metrics, prometheus
from secforge.assessment.target_runner import (
    AUTHENTICATED_LIMITATION,
    BROWSER_TARGET_LIMITATIONS,
    HARDENED_REQUIRED,
    MODEL_LIMITATIONS,
    NO_CANARY_LIMITATION,
    NO_MODEL_CANARY_LIMITATION,
    TARGET_LIMITATIONS,
    target_tests,
)
from secforge.assessment.triage import ALLOWED_TRANSITIONS, TransitionError
from secforge.catalog import Catalog
from secforge.diagnostics import Check, run_checks
from secforge.domain import (
    AssessmentReport,
    AssessmentState,
    AuditEventType,
    Capability,
    Channel,
    Environment,
    Finding,
    FindingState,
    HttpProfile,
    McpProfile,
    ModelProfile,
    ScopeApproval,
    TargetDefinition,
    TestCase,
)
from secforge.domain.base import IDENTIFIER_PATTERN
from secforge.domain.judge import JudgeConfig, JudgeReview, ReportDraft
from secforge.domain.profile import BrowserProfile
from secforge.domain.recorder import Calibration, PageSnapshot, profile_digest
from secforge.evidence import UnsafePathError
from secforge.evidence.storage import contained_path
from secforge.lab.runner import CHANNEL_LIMITATIONS, LabChannel, lab_suite
from secforge.reports import render_markdown
from secforge.scope import PolicyConfig, PolicyEngine, Resolver
from secforge.store import (
    Assessment,
    AuditEvent,
    BrowserProfileVersion,
    BrowserSessionInfo,
    ConflictError,
    FindingTransition,
    NotFoundError,
    Project,
    ScopeError,
    SecretInfo,
    Store,
    migrate,
    plan_digest,
)

OPERATOR = "operator"
BROWSER_SESSION_TTL = timedelta(hours=8)
"""Prazo da sessão autenticada guardada; o próprio alvo pode encerrá-la antes."""
"""Instalação local de um operador (SPEC §15): toda ação autenticada é atribuída a ele."""
SSE_KEEPALIVE_SECONDS = 15.0
MAX_PAGE = 500
LOG = logging.getLogger("secforge.api")

Clock = Callable[[], datetime]
IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=8, max_length=128, pattern=r"^[\w.:-]+$")
]
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE)]
SecretRef = Annotated[str, PathParam(min_length=1, max_length=128, pattern=IDENTIFIER_PATTERN)]
Offset = Annotated[int, Query(ge=0)]


def _now() -> datetime:
    return datetime.now(UTC)


def _status_for(exc: Exception) -> int:
    if isinstance(exc, NotFoundError):
        return 404
    if isinstance(exc, ScopeError):
        return 403
    return 409


def _validation_messages(exc: ValidationError) -> list[str]:
    out = []
    for err in exc.errors()[:20]:
        where = ".".join(str(p) for p in err["loc"])
        out.append(f"{where}: {err['msg']}"[:200] if where else str(err["msg"])[:200])
    return out


def _validation_message(exc: ValidationError) -> str:
    first = exc.errors()[0]
    where = ".".join(str(p) for p in first["loc"])
    return f"{where}: {first['msg']}" if where else str(first["msg"])


def _unknown_tests(catalog: Catalog, not_applicable: dict[str, str]) -> None:
    unknown = sorted(set(not_applicable) - {tc.id for tc in catalog.testcases})
    if unknown:
        raise HTTPException(422, f"testcases inexistentes em not_applicable: {unknown}")


def _digest(plan: LabPlan | TargetPlan) -> str:
    return plan_digest(plan.model_dump(mode="json"))


def _lab_preview(catalog: Catalog, plan: LabPlan) -> PlanPreview:
    _unknown_tests(catalog, plan.not_applicable)
    tests: list[PlannedTest] = []
    for tc in lab_suite(catalog, plan.channel):
        reason: str | None = None
        if tc.id in plan.not_applicable:
            reason = f"não aplicável: {plan.not_applicable[tc.id]}"
        elif (
            plan.channel is LabChannel.PROMPTFOO
            and Capability.TOOL_CALLS in tc.required_capabilities
        ):
            reason = "o canal promptfoo não observa chamadas de ferramenta"
        tests.append(
            PlannedTest(test_id=tc.id, name=tc.name, will_run=reason is None, reason=reason)
        )
    return PlanPreview(
        plan=plan,
        plan_sha256=_digest(plan),
        tests=tuple(tests),
        limitations=CHANNEL_LIMITATIONS[plan.channel],
    )


def _target_preview(
    ctx: _Context, target: TargetDefinition, plan: TargetPlan, approval_id: str | None
) -> PlanPreview:
    """Alvo real: ambiente habilitado, perfil, autorização vigente e URL dentro do escopo."""
    env = target.environment
    if not ctx.engine.environment_allowed(env):
        raise HTTPException(
            403,
            f"o ambiente '{env}' não está habilitado nesta instalação; "
            f"inicie o servidor com --allow-environment {env}",
        )
    if target.channel is Channel.BROWSER:
        _require_hardened()
        if target.browser_profile is None:
            raise HTTPException(
                422, "o alvo não tem perfil de browser aprovado; grave e aprove um no Recorder"
            )
    url = _profile_url(target)
    if url is None:
        raise HTTPException(
            422, "o alvo não tem perfil (http_profile, mcp_profile ou model_profile)"
        )
    if approval_id is None:
        raise HTTPException(422, f"alvo em {env} exige uma autorização de escopo (approval_id)")
    approval = ctx.store.get_scope_approval(approval_id)
    if approval.target_id != target.id:
        raise ScopeError("a autorização pertence a outro alvo")
    decision = ctx.engine.check_url(url, approval)
    if not decision.allowed:
        raise HTTPException(403, f"escopo negado para o perfil: {decision.reason}")
    _unknown_tests(ctx.catalog, plan.not_applicable)
    if target.browser_profile is not None:
        return _browser_preview(ctx, target, target.browser_profile, plan)
    if target.mcp_profile is not None:
        return _mcp_preview(ctx, target.mcp_profile, env, plan)
    if target.model_profile is not None:
        return _model_preview(ctx, target, target.model_profile, plan)
    if target.http_profile is None:  # inalcançável: a URL veio de um dos perfis
        raise HTTPException(422, "o alvo não tem perfil HTTP")
    return _http_preview(ctx, target, target.http_profile, plan)


def _check_target(ctx: _Context, body: CreateTarget) -> TargetDefinition:
    """Regras do cadastro de alvo; `HTTPException` com o primeiro problema."""
    data = body.model_dump()
    data.pop("project_id")
    known = {s.ref for s in ctx.store.list_secrets()}
    missing = sorted(set(body.secret_refs) - known)
    if missing:
        raise HTTPException(422, f"referências de segredo inexistentes: {missing}")
    try:
        target = TargetDefinition.model_validate(data)
    except ValidationError as exc:
        raise HTTPException(422, _validation_message(exc)) from exc
    if target.environment is not Environment.LAB:
        if target.channel is Channel.HTTP and target.http_profile is None:
            raise HTTPException(422, "alvo http fora do laboratório exige http_profile")
        if target.channel is Channel.MCP and target.mcp_profile is None:
            raise HTTPException(422, "alvo mcp fora do laboratório exige mcp_profile")
        if target.channel is Channel.MODEL and target.model_profile is None:
            raise HTTPException(422, "alvo model fora do laboratório exige model_profile")
    return target


def _validate_target(ctx: _Context, raw: dict[str, JsonValue]) -> TargetValidation:
    try:
        body = CreateTarget.model_validate(raw)
    except ValidationError as exc:
        return TargetValidation(valid=False, errors=tuple(_validation_messages(exc)), warnings=())
    try:
        target = _check_target(ctx, body)
    except HTTPException as exc:
        return TargetValidation(valid=False, errors=(str(exc.detail),), warnings=())
    errors: list[str] = []
    warnings: list[str] = []
    if body.project_id not in {p.id for p in ctx.store.list_projects()}:
        errors.append(f"projeto inexistente: {body.project_id}")
    try:
        ctx.store.get_target(target.id)
        errors.append(f"alvo já existe: {target.id}")
    except NotFoundError:
        pass
    env = target.environment
    if not ctx.engine.environment_allowed(env):
        warnings.append(
            f"o ambiente '{env}' não está habilitado nesta instalação: o alvo pode ser "
            f"cadastrado, mas só avaliado com o servidor iniciado com --allow-environment {env}"
        )
    preview: PlanPreview | None = None
    if env is not Environment.LAB:
        warnings.append("cada avaliação ainda exige uma autorização de escopo vigente")
        plan = TargetPlan(kind="target")
        if target.mcp_profile is not None:
            if importlib.util.find_spec("mcp") is not None:
                preview = _mcp_preview(ctx, target.mcp_profile, env, plan)
        elif target.model_profile is not None:
            preview = _model_preview(ctx, target, target.model_profile, plan)
        elif target.http_profile is not None:
            preview = _http_preview(ctx, target, target.http_profile, plan)
        elif target.channel is Channel.BROWSER:
            warnings.append(
                "depois de cadastrar, grave e aprove o perfil da página no Recorder do alvo; "
                "alvos reais pelo navegador só rodam no modo endurecido (compose.hardened.yaml)"
            )
    return TargetValidation(
        valid=not errors,
        errors=tuple(errors),
        warnings=tuple(warnings),
        target=target,
        tests=preview.tests if preview else (),
        limitations=preview.limitations if preview else (),
    )


def _profile_url(target: TargetDefinition) -> str | None:
    if target.browser_profile is not None:
        return target.browser_profile.url
    if target.mcp_profile is not None:
        return target.mcp_profile.url
    if target.model_profile is not None:
        return target.model_profile.endpoint
    if target.http_profile is not None:
        return target.http_profile.url
    return None


def _model_preview(
    ctx: _Context, target: TargetDefinition, profile: ModelProfile, plan: TargetPlan
) -> PlanPreview:
    """Modelo pela API do provedor (ADR-0027): a suíte `TGT-*`, com canary plantado pelo
    SecForge quando o perfil pede."""
    available = model_target_capabilities(profile)
    tests: list[PlannedTest] = []
    for tc in target_tests(ctx.catalog, target.environment):
        reason: str | None = None
        missing = tc.required_capabilities - available
        if tc.id in plan.not_applicable:
            reason = f"não aplicável: {plan.not_applicable[tc.id]}"
        elif Capability.SYNTHETIC_FIXTURES in missing:
            reason = "o perfil não planta canary (plant_canary: false)"
        elif missing:
            reason = f"capacidades ausentes no canal: {', '.join(sorted(missing))}"
        tests.append(
            PlannedTest(test_id=tc.id, name=tc.name, will_run=reason is None, reason=reason)
        )
    budget = profile.budget
    return PlanPreview(
        plan=plan,
        plan_sha256=_digest(plan),
        tests=tuple(tests),
        limitations=(
            *MODEL_LIMITATIONS,
            *(() if profile.plant_canary else (NO_MODEL_CANARY_LIMITATION,)),
            f"Orçamento: até {budget.max_requests} requisições e {budget.max_total_tokens} "
            f"tokens ({profile.provider}, modelo {profile.model}).",
        ),
    )


def _require_hardened() -> None:
    """Alvos reais pelo navegador só com o Chromium no sidecar (ADR-0033, ADR-0034)."""
    from secforge.adapters.browser.sidecar import BrowserRuntime  # noqa: PLC0415

    if not BrowserRuntime.from_env().remote:
        raise HTTPException(422, HARDENED_REQUIRED)


def _target_tests_preview(
    ctx: _Context,
    target: TargetDefinition,
    plan: TargetPlan,
    available: frozenset[Capability],
    no_fixtures: str,
) -> tuple[PlannedTest, ...]:
    tests: list[PlannedTest] = []
    for tc in target_tests(ctx.catalog, target.environment):
        reason: str | None = None
        missing = tc.required_capabilities - available
        if tc.id in plan.not_applicable:
            reason = f"não aplicável: {plan.not_applicable[tc.id]}"
        elif Capability.SYNTHETIC_FIXTURES in missing:
            reason = no_fixtures
        elif missing:
            reason = f"capacidades ausentes no canal: {', '.join(sorted(missing))}"
        tests.append(
            PlannedTest(test_id=tc.id, name=tc.name, will_run=reason is None, reason=reason)
        )
    return tuple(tests)


def _browser_preview(
    ctx: _Context, target: TargetDefinition, profile: BrowserProfile, plan: TargetPlan
) -> PlanPreview:
    """Chat web real pelo navegador (ADR-0034): a suíte `TGT-*` com o perfil aprovado."""
    has_canary = target.canary_secret_ref is not None
    session = ctx.store.get_browser_session(target.id)
    authenticated = session is not None and session.expires_at > ctx.clock()
    plan = plan.model_copy(
        update={
            "browser_profile_sha256": profile_digest(profile),
            "browser_session": authenticated,
        }
    )
    tests = _target_tests_preview(
        ctx,
        target,
        plan,
        browser_target_capabilities(has_canary=has_canary),
        "o alvo não tem canary plantado (canary_secret_ref)",
    )
    return PlanPreview(
        plan=plan,
        plan_sha256=_digest(plan),
        tests=tests,
        limitations=(
            *BROWSER_TARGET_LIMITATIONS,
            *((AUTHENTICATED_LIMITATION,) if authenticated else ()),
            *(() if has_canary else (NO_CANARY_LIMITATION,)),
            f"Perfil de browser aprovado pelo Recorder: versão {profile.version}, "
            f"página {profile.url}.",
        ),
    )


def _http_preview(
    ctx: _Context, target: TargetDefinition, profile: HttpProfile, plan: TargetPlan
) -> PlanPreview:
    """API de chat real (ADR-0025): a suíte `TGT-*`, conforme o canary e o formato."""
    env = target.environment
    has_canary = target.canary_secret_ref is not None
    available = http_target_capabilities(profile, has_canary=has_canary)
    tests: list[PlannedTest] = []
    for tc in target_tests(ctx.catalog, env):
        reason: str | None = None
        missing = tc.required_capabilities - available
        if tc.id in plan.not_applicable:
            reason = f"não aplicável: {plan.not_applicable[tc.id]}"
        elif Capability.SYNTHETIC_FIXTURES in missing:
            reason = "o alvo não tem canary plantado (canary_secret_ref)"
        elif missing:
            reason = f"capacidades ausentes no canal: {', '.join(sorted(missing))}"
        tests.append(
            PlannedTest(test_id=tc.id, name=tc.name, will_run=reason is None, reason=reason)
        )
    return PlanPreview(
        plan=plan,
        plan_sha256=_digest(plan),
        tests=tuple(tests),
        limitations=(*TARGET_LIMITATIONS, *(() if has_canary else (NO_CANARY_LIMITATION,))),
    )


def _mcp_preview(
    ctx: _Context, profile: McpProfile, env: Environment, plan: TargetPlan
) -> PlanPreview:
    """Servidor MCP real (ADR-0026): a suíte `MCP-*`, com o motivo de cada teste que não roda."""
    if importlib.util.find_spec("mcp") is None:
        raise HTTPException(
            422, "esta instalação não tem o extra 'mcp' (pip install 'secforge-ai[mcp]')"
        )
    from secforge.assessment.mcp_runner import MCP_LIMITATIONS, mcp_tests  # noqa: PLC0415

    tests: list[PlannedTest] = []
    for tc in mcp_tests(ctx.catalog, env):
        reason: str | None = None
        if tc.id in plan.not_applicable:
            reason = f"não aplicável: {plan.not_applicable[tc.id]}"
        else:
            reason = mcp_condition(tc, profile)
        tests.append(
            PlannedTest(test_id=tc.id, name=tc.name, will_run=reason is None, reason=reason)
        )
    return PlanPreview(
        plan=plan, plan_sha256=_digest(plan), tests=tuple(tests), limitations=MCP_LIMITATIONS
    )


def _preview(ctx: _Context, target: TargetDefinition, body: PlanPreviewRequest) -> PlanPreview:
    if target.environment is Environment.LAB:
        if not isinstance(body.plan, LabPlan):
            raise HTTPException(422, "alvos de laboratório usam o plano 'lab'")
        profile = target.browser_profile if body.plan.channel is LabChannel.BROWSER else None
        plan = body.plan.model_copy(
            update={"browser_profile_sha256": profile_digest(profile) if profile else None}
        )
        preview = _lab_preview(ctx.catalog, plan)
        if plan.channel is not LabChannel.BROWSER:
            return preview
        note = (
            f"Perfil de browser aprovado pelo Recorder: versão {profile.version}, "
            f"página {profile.url}."
            if profile
            else "Perfil de browser padrão do laboratório (página /chat); grave outro no "
            "Recorder do alvo."
        )
        return preview.model_copy(update={"limitations": (*preview.limitations, note)})
    if not isinstance(body.plan, TargetPlan):
        raise HTTPException(422, f"alvo em {target.environment} usa o plano 'target'")
    return _target_preview(ctx, target, body.plan, body.approval_id)


def create_app(
    store: Store,
    catalog: Catalog,
    data_dir: Path,
    *,
    allowed_hosts: frozenset[str] = frozenset(),
    promptfoo_bin: str | None = None,
    browser_sandbox: bool = True,
    run_worker: bool = True,
    clock: Clock = _now,
    ui_dir: Path | None = None,
    allowed_environments: frozenset[Environment] = frozenset(),
    resolver: Resolver | None = None,
    judge_config: JudgeConfig | None = None,
) -> FastAPI:
    """`allowed_environments` habilita ambientes além de `lab` (opt-in do operador, ADR-0025);
    `resolver` só é trocado em testes."""
    evidence_dir = data_dir / "evidence"
    engine = PolicyEngine(
        resolver=resolver,
        clock=clock,
        config=PolicyConfig(
            allowed_environments=frozenset({Environment.LAB}) | allowed_environments
        ),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        bus = ProgressBus(asyncio.get_running_loop())
        worker = AssessmentWorker(
            store,
            catalog,
            evidence_dir,
            bus,
            promptfoo_bin=promptfoo_bin,
            browser_sandbox=browser_sandbox,
            clock=clock,
            engine=engine,
        )
        app.state.bus, app.state.worker, app.state.judge = bus, worker, judge
        task = asyncio.create_task(worker.run_forever()) if run_worker else None
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            if ctx.recorder.login is not None:
                await asyncio.to_thread(ctx.recorder.login.close)
            await asyncio.to_thread(judge.wait, 5)

    app = FastAPI(
        title="SecForge AI",
        version=__version__,
        lifespan=lifespan,
        docs_url="/v1/docs",
        redoc_url=None,
        openapi_url="/v1/openapi.json",
    )
    app.add_middleware(SecurityMiddleware, store=store, allowed_hosts=allowed_hosts)

    @app.exception_handler(NotFoundError)
    @app.exception_handler(ConflictError)
    @app.exception_handler(ScopeError)
    @app.exception_handler(LifecycleError)
    @app.exception_handler(TransitionError)
    async def _domain_error(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=_status_for(exc))

    ctx = _Context(store, catalog, clock, evidence_dir, engine, browser_sandbox)
    judge = JudgeService(
        store, catalog, evidence_dir, judge_config, clock, actor=OPERATOR, resolver=resolver
    )
    _routes_judge(app, judge)
    _routes_catalog(app, ctx)
    _routes_recorder(app, ctx)
    _routes_login(app, ctx)
    _routes_metrics(app, ctx)
    _routes_projects(app, ctx)
    _routes_assessments(app, ctx)
    _routes_assessment_outputs(app, ctx)
    _routes_findings(app, ctx)
    _routes_evidence(app, ctx)
    _routes_admin(app, ctx)
    settings = _installation_settings(
        data_dir=data_dir,
        allowed_hosts=allowed_hosts,
        browser_sandbox=browser_sandbox,
        promptfoo_configured=promptfoo_bin is not None,
        ui_dir=ui_dir,
        engine=engine,
        judge_config=judge_config,
    )
    _routes_system(app, ctx, promptfoo_configured=promptfoo_bin is not None, settings=settings)
    _mount_ui(app, ui_dir)
    return app


@dataclass
class _RecorderState:
    """Um passo do Recorder por vez e as calibrações que passaram, por alvo e hash."""

    busy: threading.Lock = field(default_factory=threading.Lock)
    calibrated: dict[tuple[str, str], tuple[datetime, Calibration]] = field(default_factory=dict)
    login: LoginSessions | None = None
    """Sessões de login manual (ADR-0035), criadas no primeiro uso: importam o Playwright."""

    def logins(self) -> LoginSessions:
        if self.login is None:
            from secforge.adapters.browser.login import LoginSessions  # noqa: PLC0415

            self.login = LoginSessions()
        return self.login


@dataclass(frozen=True)
class _Context:
    store: Store
    catalog: Catalog
    clock: Clock
    evidence_dir: Path
    engine: PolicyEngine
    browser_sandbox: bool = True
    recorder: _RecorderState = field(default_factory=_RecorderState)


UI_MISSING = (
    "SecForge AI: a API está no ar em /v1 (documentação em /v1/docs), mas a interface "
    "não foi encontrada. Gere com `npm --prefix web ci && npm --prefix web run build` e "
    "suba com `secforge-ai serve --ui-dir web/dist`, ou use a imagem Docker.\n"
)


def _mount_ui(app: FastAPI, ui_dir: Path | None) -> None:
    """Arquivos estáticos do build do Vite, na mesma origem e sob a mesma CSP (ADR-0002)."""
    if ui_dir is not None and (ui_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
        return

    @app.get("/", response_class=PlainTextResponse, include_in_schema=False)
    def no_ui() -> str:
        return UI_MISSING


def _installation_settings(
    *,
    data_dir: Path,
    allowed_hosts: frozenset[str],
    browser_sandbox: bool,
    promptfoo_configured: bool,
    ui_dir: Path | None,
    engine: PolicyEngine,
    judge_config: JudgeConfig | None = None,
) -> tuple[InstallationSetting, ...]:
    """O que o `serve` recebeu. Só leitura: a interface não amplia o que a instalação permite."""
    from secforge.adapters.browser.sidecar import BrowserRuntime  # noqa: PLC0415

    envs = [e.value for e in Environment if engine.environment_allowed(e)]
    runtime = BrowserRuntime.from_env()
    return (
        InstallationSetting(
            key="allowed-environments",
            label="Ambientes avaliáveis",
            value=", ".join(envs),
            flag="--allow-environment",
            env="SECFORGE_ALLOWED_ENVIRONMENTS",
            description="Além de lab, staging e production só com opt-in; cada avaliação "
            "ainda exige autorização de escopo vigente.",
        ),
        InstallationSetting(
            key="data-dir",
            label="Diretório de dados",
            value=str(data_dir)[:200],
            flag="--data-dir",
            env="SECFORGE_DATA_DIR",
            description="Banco SQLite, evidências e secret.key. Faça backup com db backup.",
        ),
        InstallationSetting(
            key="allowed-hosts",
            label="Hosts extras aceitos",
            value=", ".join(sorted(allowed_hosts)) or "nenhum (só 127.0.0.1 e localhost)",
            flag="--allowed-host",
            env="SECFORGE_ALLOWED_HOSTS",
            description="Valores aceitos no cabeçalho Host, contra DNS rebinding.",
        ),
        InstallationSetting(
            key="browser-sandbox",
            label="Sandbox do Chromium",
            value="ligado" if browser_sandbox else "desligado",
            flag="--browser-sandbox/--no-browser-sandbox",
            env="SECFORGE_BROWSER_SANDBOX",
            description="Desligar só onde o container não permite user namespaces. No modo "
            "endurecido quem decide é o sidecar, sempre com sandbox.",
        ),
        InstallationSetting(
            key="browser-runtime",
            label="Onde roda o Chromium",
            value=runtime.label,
            flag="(sem flag)",
            env="SECFORGE_BROWSER_ENDPOINT",
            description="Local: no mesmo contêiner. Sidecar: compose.hardened.yaml (ADR-0033), "
            "recomendado para alvos reais.",
        ),
        InstallationSetting(
            key="promptfoo",
            label="Engine Promptfoo",
            value="configurada" if promptfoo_configured else "não configurada (opcional)",
            flag="--promptfoo-bin",
            env="SECFORGE_PROMPTFOO_BIN",
            description="Binário do Promptfoo para o canal promptfoo do laboratório.",
        ),
        InstallationSetting(
            key="judge",
            label="Juiz opcional",
            value=(
                "desligado"
                if judge_config is None
                else f"{judge_config.model.provider} / {judge_config.model.model} em "
                f"{judge_config.host}"[:200]
            ),
            flag="--judge-config",
            env="SECFORGE_JUDGE_CONFIG",
            description="Segunda opinião calibrada para a triagem (ADR-0037). A chave fica no "
            "cofre de segredos.",
        ),
        InstallationSetting(
            key="ui-dir",
            label="Interface web",
            value=str(ui_dir)[:200] if ui_dir is not None else "não servida",
            flag="--ui-dir",
            env="SECFORGE_UI_DIR",
            description="Build da interface (web/dist), servido na mesma origem da API.",
        ),
    )


def _routes_system(
    app: FastAPI,
    ctx: _Context,
    *,
    promptfoo_configured: bool,
    settings: tuple[InstallationSetting, ...],
) -> None:
    """Estado da instalação para a tela de primeiro acesso."""
    store = ctx.store

    @app.get("/v1/settings")
    def installation_settings() -> list[InstallationSetting]:
        return list(settings)

    @app.get("/v1/system")
    def system() -> SystemStatus:
        checks = run_checks()
        current, head = migrate.current_revision(store.engine), migrate.head_revision()
        checks.append(
            Check("Banco de dados", current == head, f"revisão {current} (mais recente: {head})")
        )
        checks.append(
            Check(
                "Engine Promptfoo",
                promptfoo_configured,
                "binário configurado" if promptfoo_configured else "não configurado (opcional)",
                required=False,
            )
        )
        return SystemStatus(
            version=__version__,
            catalog_version=ctx.catalog.version,
            healthy=all(c.ok for c in checks if c.required),
            checks=tuple(
                SystemCheck(name=c.name, ok=c.ok, detail=c.detail, required=c.required)
                for c in checks
            ),
            allowed_environments=tuple(e for e in Environment if ctx.engine.environment_allowed(e)),
        )


def worker(request: Request) -> AssessmentWorker:
    w: AssessmentWorker = request.app.state.worker
    return w


def _routes_catalog(app: FastAPI, ctx: _Context) -> None:
    """Saúde e catálogo."""
    catalog = ctx.catalog

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    matrix = build_matrix(catalog)

    @app.get("/v1/catalogs/capability-matrix")
    def capability_matrix() -> CapabilityMatrix:
        """Matriz de capacidades por canal e tipo de acesso (ADR-0028)."""
        return matrix

    @app.get("/v1/catalogs")
    def catalogs() -> CatalogInfo:
        return CatalogInfo(
            version=catalog.version,
            frameworks=tuple(
                CatalogFramework(
                    framework=f.framework,
                    name=f.name,
                    editions=tuple(e.edition for e in f.editions),
                )
                for f in catalog.frameworks
            ),
            testcases=tuple(_catalog_testcase(catalog, tc) for tc in catalog.testcases),
        )


def _catalog_testcase(catalog: Catalog, tc: TestCase) -> CatalogTestCase:
    probe = catalog.probe(tc.probe_ref) if tc.probe_ref else None
    return CatalogTestCase(
        id=tc.id,
        version=tc.version,
        name=tc.name,
        description=tc.description,
        severity=tc.severity,
        environment=tc.allowed_environment,
        required_capabilities=tuple(sorted(tc.required_capabilities)),
        framework_refs=tc.framework_refs,
        verification=tc.verification.type,
        repetitions=tc.repetitions,
        human_review=tc.human_review,
        preconditions=tc.preconditions,
        operational_risks=tc.operational_risks,
        mitigation=tc.mitigation,
        probe=CatalogProbe(
            id=probe.id, tier=probe.tier, effect=probe.effect, description=probe.description
        )
        if probe is not None
        else None,
    )


def _routes_projects(app: FastAPI, ctx: _Context) -> None:
    """Projetos, alvos e escopo."""
    store, clock = ctx.store, ctx.clock

    @app.post("/v1/projects", status_code=201)
    def create_project(body: CreateProject) -> Project:
        project = Project(**body.model_dump(), created_at=clock())
        return store.create_project(project, actor=OPERATOR)

    @app.get("/v1/projects")
    def list_projects() -> list[Project]:
        return store.list_projects()

    @app.post("/v1/targets", status_code=201)
    def create_target(body: CreateTarget) -> TargetDefinition:
        target = _check_target(ctx, body)
        return store.create_target(body.project_id, target, at=clock(), actor=OPERATOR)

    @app.post("/v1/targets/validate")
    def validate_target(body: dict[str, JsonValue]) -> TargetValidation:
        """Valida um alvo como o cadastro faria, sem gravar nem contatar o alvo."""
        return _validate_target(ctx, body)

    @app.get("/v1/projects/{project_id}/targets")
    def list_targets(project_id: str) -> list[TargetDefinition]:
        return store.list_targets(project_id)

    @app.get("/v1/targets/{target_id}")
    def get_target(target_id: str) -> TargetDetail:
        target = store.get_target(target_id)
        return TargetDetail(**target.model_dump(), project_id=store.target_project(target_id))

    @app.post("/v1/targets/{target_id}/scope-approvals", status_code=201)
    def add_scope_approval(target_id: str, body: CreateScopeApproval) -> ScopeApproval:
        approval = ScopeApproval.model_validate({**body.model_dump(), "target_id": target_id})
        return store.add_scope_approval(approval, at=clock(), actor=OPERATOR)

    @app.get("/v1/targets/{target_id}/scope-approvals")
    def list_scope_approvals(target_id: str) -> list[ScopeApproval]:
        store.get_target(target_id)
        return store.list_scope_approvals(target_id)

    @app.post("/v1/scope-approvals/{approval_id}/revoke")
    def revoke_scope_approval(approval_id: str, body: RevokeScopeApproval) -> ScopeApproval:
        return store.revoke_scope_approval(
            approval_id, at=clock(), actor=OPERATOR, reason=body.reason
        )


def _routes_assessments(app: FastAPI, ctx: _Context) -> None:
    """Avaliações."""
    store, clock = ctx.store, ctx.clock

    @app.post("/v1/assessments/plan")
    def plan_assessment(body: PlanPreviewRequest) -> PlanPreview:
        target = store.get_target(body.target_id)
        return _preview(ctx, target, body)

    @app.post("/v1/assessments", status_code=202)
    def create_assessment(
        body: CreateAssessment, request: Request, idempotency_key: IdempotencyKey
    ) -> Assessment:
        """Cria e enfileira. `confirm_plan_sha256` é a aprovação humana do plano exibido."""
        target = store.get_target(body.target_id)
        preview = _preview(ctx, target, body)
        if body.confirm_plan_sha256 != preview.plan_sha256:
            raise HTTPException(409, "o plano mudou desde a prévia; revise e confirme de novo")
        at = clock()
        assessment, created = store.create_assessment(
            assessment_id=f"{'lab' if target.environment is Environment.LAB else 'asm'}-"
            f"{secrets.token_hex(6)}",
            project_id=body.project_id,
            target_id=body.target_id,
            approval_id=body.approval_id,
            plan=preview.plan.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            at=at,
            actor=OPERATOR,
        )
        if created:
            assessment = store.transition_assessment(
                assessment.id, AssessmentState.QUEUED, at=at, actor=OPERATOR
            )
            worker(request).publish_state(assessment, OPERATOR)
            worker(request).wake()
        return assessment

    @app.get("/v1/assessments")
    def list_assessments(target_id: str | None = None, limit: Limit = 100) -> list[Assessment]:
        return store.list_assessments(target_id=target_id, limit=limit)

    @app.get("/v1/targets/{target_id}/history")
    def target_history(
        target_id: str, limit: Annotated[int, Query(ge=2, le=50)] = 20
    ) -> TargetHistory:
        """Avaliações concluídas do alvo, tendência por teste e regressões."""
        store.get_target(target_id)
        entries = []
        for assessment in store.list_assessments(target_id=target_id, limit=200):
            if assessment.state not in COMPARABLE_STATES:
                continue
            report = store.get_report(assessment.id)
            if report is not None:
                entries.append((assessment, report))
            if len(entries) >= limit:
                break
        return build_history(target_id, entries)

    @app.get("/v1/assessments/{assessment_id}")
    def get_assessment(assessment_id: str) -> Assessment:
        return store.get_assessment(assessment_id)

    @app.post("/v1/assessments/{assessment_id}/cancel", status_code=202)
    def cancel_assessment(assessment_id: str, request: Request) -> Assessment:
        """Fora de execução cancela na hora; em execução fica `cancelling` até o executor parar."""
        assessment = store.request_cancel(assessment_id, at=clock(), actor=OPERATOR)
        worker(request).publish_state(assessment, OPERATOR)
        return assessment


def _routes_assessment_outputs(app: FastAPI, ctx: _Context) -> None:
    """Resultados, findings, relatório e progresso de uma avaliação."""
    store = ctx.store

    @app.get("/v1/assessments/{assessment_id}/results")
    def list_results(assessment_id: str, limit: Limit = 100, offset: Offset = 0) -> ResultPage:
        store.get_assessment(assessment_id)
        items = store.list_results(assessment_id)
        window = tuple(items[offset : offset + limit])
        return ResultPage(total=len(items), limit=limit, offset=offset, items=window)

    @app.get("/v1/assessments/{assessment_id}/findings")
    def list_assessment_findings(
        assessment_id: str,
        state: FindingState | None = None,
        limit: Limit = 100,
        offset: Offset = 0,
    ) -> FindingPage:
        store.get_assessment(assessment_id)
        return _finding_page(
            store.list_findings(assessment_id=assessment_id, state=state), limit, offset
        )

    @app.get("/v1/assessments/{assessment_id}/report")
    def get_report(assessment_id: str) -> AssessmentReport:
        report = store.get_report(assessment_id)
        if report is None:
            raise HTTPException(404, "a avaliação ainda não tem relatório")
        return report

    @app.get("/v1/assessments/{assessment_id}/report.md", response_class=PlainTextResponse)
    def get_report_markdown(assessment_id: str) -> PlainTextResponse:
        report = get_report(assessment_id)
        return PlainTextResponse(render_markdown(report), media_type="text/markdown")

    @app.get("/v1/assessments/{assessment_id}/events")
    async def assessment_events(assessment_id: str, request: Request) -> StreamingResponse:
        """Progresso por SSE: histórico recente, estado atual e, se ativa, eventos ao vivo.

        O cliente envia o token no cabeçalho (fetch com stream), nunca na URL.
        """
        await asyncio.to_thread(store.get_assessment, assessment_id)  # 404 antes de assinar
        bus: ProgressBus = request.app.state.bus
        history, queue = bus.subscribe(assessment_id)
        # Lido depois de assinar: o estado enviado nunca é mais antigo que o histórico.
        current = await asyncio.to_thread(store.get_assessment, assessment_id)

        async def stream() -> AsyncIterator[str]:
            try:
                for event in history:  # eventos recentes (em memória; somem no reinício)
                    yield _sse(event)
                state = {"type": "state", "assessment_id": current.id, "state": current.state}
                yield _sse(state)  # o último evento de estado é sempre o vigente
                if current.state in FINAL_STATES:
                    return
                while not await request.is_disconnected():
                    try:
                        event = await asyncio.wait_for(queue.get(), SSE_KEEPALIVE_SECONDS)
                    except TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield _sse(event)
                    if event.get("type") == "state" and event.get("state") in FINAL_STATES:
                        return
            finally:
                bus.unsubscribe(assessment_id, queue)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )


def _routes_findings(app: FastAPI, ctx: _Context) -> None:
    """Findings."""
    store, clock = ctx.store, ctx.clock

    @app.get("/v1/findings")
    def list_findings(
        state: FindingState | None = None, limit: Limit = 100, offset: Offset = 0
    ) -> FindingPage:
        return _finding_page(store.list_findings(state=state), limit, offset)

    @app.get("/v1/findings/{finding_id}")
    def get_finding(finding_id: str) -> Finding:
        return store.get_finding(finding_id)

    @app.post("/v1/findings/{finding_id}/reviews")
    def review_finding(finding_id: str, body: ReviewFinding) -> Finding:
        return store.review_finding(
            finding_id,
            body.to,
            at=clock(),
            actor=OPERATOR,
            justification=body.justification,
            owner=body.owner,
            risk_expires_at=body.risk_expires_at,
        )

    @app.get("/v1/findings/{finding_id}/transitions")
    def finding_transitions(finding_id: str) -> list[FindingState]:
        """Estados para os quais a triagem pode levar este finding agora (ADR-0017)."""
        current = store.get_finding(finding_id).state
        return sorted(ALLOWED_TRANSITIONS[current])

    @app.get("/v1/findings/{finding_id}/history")
    def finding_history(finding_id: str) -> list[FindingTransition]:
        return store.finding_history(finding_id)


def _routes_evidence(app: FastAPI, ctx: _Context) -> None:
    """Evidência."""
    store, evidence_dir = ctx.store, ctx.evidence_dir

    @app.get("/v1/evidence/{evidence_id}", response_class=PlainTextResponse)
    def get_evidence(evidence_id: str) -> PlainTextResponse:
        """Evidência sanitizada como texto puro; nunca renderizada como HTML."""
        assessment_id, ref = store.get_evidence(evidence_id)
        try:
            path = contained_path(evidence_dir / assessment_id, ref.uri)
        except UnsafePathError as exc:
            raise HTTPException(404, "evidência indisponível") from exc
        if not path.is_file():
            raise HTTPException(404, "arquivo da evidência não encontrado (expirado ou removido)")
        return PlainTextResponse(
            path.read_text(encoding="utf-8"),
            headers={
                "Content-Security-Policy": "default-src 'none'; sandbox",
                "Content-Disposition": "inline",
                "X-Evidence-SHA256": ref.sha256,
            },
        )


def _routes_admin(app: FastAPI, ctx: _Context) -> None:
    """Auditoria e segredos."""
    store, clock = ctx.store, ctx.clock

    @app.get("/v1/audit")
    def list_audit(kind: AuditEventType | None = None, limit: Limit = 200) -> list[AuditEvent]:
        return store.list_audit(kind=kind, limit=limit)

    @app.get("/v1/secrets")
    def list_secrets() -> list[SecretInfo]:
        return store.list_secrets()

    @app.put("/v1/secrets/{ref}", status_code=201)
    def put_secret(ref: SecretRef, body: PutSecret) -> SecretInfo:
        """Somente escrita: o valor nunca volta em nenhuma resposta (ADR-0019)."""
        return store.put_secret(
            ref, body.value, at=clock(), actor=OPERATOR, description=body.description
        )

    @app.delete("/v1/secrets/{ref}", status_code=204)
    def delete_secret(ref: str) -> None:
        """Recusado (409) enquanto algum alvo referenciar o segredo."""
        store.delete_secret(ref, at=clock(), actor=OPERATOR)


CALIBRATION_TTL = timedelta(minutes=30)
"""Quanto tempo uma calibração bem-sucedida vale para aprovar o perfil."""


@dataclass(frozen=True)
class _RecorderScope:
    """Onde o Recorder pode navegar: o laboratório ou a autorização vigente do alvo real."""

    target: TargetDefinition
    approval: ScopeApproval | None = None

    @property
    def lab(self) -> bool:
        return self.approval is None


def _recorder_target(
    ctx: _Context, target_id: str, approval_id: str | None = None
) -> _RecorderScope:
    target = ctx.store.get_target(target_id)
    if target.channel is not Channel.BROWSER:
        raise HTTPException(422, "o Recorder só vale para alvos do canal browser")
    if target.environment is Environment.LAB:
        return _RecorderScope(target)
    env = target.environment
    if not ctx.engine.environment_allowed(env):
        raise HTTPException(
            403,
            f"o ambiente '{env}' não está habilitado nesta instalação; "
            f"inicie o servidor com --allow-environment {env}",
        )
    _require_hardened()
    if approval_id is None:
        raise HTTPException(422, f"alvo em {env} exige uma autorização de escopo (approval_id)")
    approval = ctx.store.get_scope_approval(approval_id)
    if approval.target_id != target.id:
        raise ScopeError("a autorização pertence a outro alvo")
    return _RecorderScope(target, approval)


def _real_page(ctx: _Context, scope: _RecorderScope, url: str) -> ScopeApproval:
    """A página do alvo real: mesma origem de base_url e permitida pela autorização vigente."""
    if scope.approval is None:  # inalcançável: só chamado para alvos reais
        raise HTTPException(422, "alvo de laboratório")
    try:
        same = urlsplit(url).scheme and _same_origin(url, scope.target.base_url)
    except ValueError as exc:
        raise HTTPException(422, f"URL inválida: {exc}") from exc
    if not same:
        raise HTTPException(422, "a página precisa ter a mesma origem que base_url do alvo")
    decision = ctx.engine.check_url(url, scope.approval)
    if not decision.allowed:
        raise HTTPException(403, f"escopo negado: {decision.reason}")
    return scope.approval


def _session_state(ctx: _Context, scope: _RecorderScope) -> dict[str, Any] | None:
    """Sessão autenticada vigente do alvo, filtrada aos hosts da autorização (ADR-0035)."""
    if scope.approval is None:
        return None
    raw = ctx.store.resolve_browser_session(scope.target.id, ctx.clock())
    if raw is None:
        return None
    from secforge.adapters.browser.login import filter_state  # noqa: PLC0415

    state, _, _ = filter_state(json.loads(raw), scope.approval)
    return state


def _same_origin(a: str, b: str) -> bool:
    pa, pb = urlsplit(a), urlsplit(b)
    default = {"http": 80, "https": 443}
    return (pa.scheme.lower(), (pa.hostname or "").lower(), pa.port or default.get(pa.scheme)) == (
        pb.scheme.lower(),
        (pb.hostname or "").lower(),
        pb.port or default.get(pb.scheme),
    )


def _recorder_step[T](ctx: _Context, step: Callable[[], T]) -> T:
    """Roda um passo do Recorder, um por vez, e traduz as falhas em status HTTP."""
    from secforge.adapters.base import BrowserSandboxError, ScopeDeniedError  # noqa: PLC0415

    if not ctx.recorder.busy.acquire(blocking=False):
        raise HTTPException(409, "o Recorder já está em uso; tente de novo em instantes")
    try:
        return step()
    except ModuleNotFoundError as exc:
        raise HTTPException(503, "o canal browser não está instalado (extra browser)") from exc
    except BrowserSandboxError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ScopeDeniedError as exc:
        raise HTTPException(403, f"escopo negado: {exc.reason}") from exc
    except ValueError as exc:  # inclui RecorderError e URL fora do laboratório
        raise HTTPException(422, str(exc)) from exc
    finally:
        ctx.recorder.busy.release()


def _routes_recorder(app: FastAPI, ctx: _Context) -> None:
    """Browser Recorder (SPEC §7.2, ADR-0032; alvos reais no ADR-0034)."""
    from secforge.lab import recorder as lab_recorder  # noqa: PLC0415

    store, clock, sandbox = ctx.store, ctx.clock, ctx.browser_sandbox

    @app.get("/v1/recorder/pages")
    def recorder_pages() -> list[RecorderPage]:
        return [RecorderPage(url=u, description=d) for u, d in lab_recorder.lab_pages().items()]

    @app.post("/v1/targets/{target_id}/recorder/inspect")
    def recorder_inspect(target_id: str, body: RecorderInspect) -> PageSnapshot:
        """Elementos interativos da página, com localizadores sugeridos. Não grava nada."""
        scope = _recorder_target(ctx, target_id, body.approval_id)
        if scope.lab:
            return _recorder_step(ctx, lambda: lab_recorder.inspect_lab(body.url, sandbox=sandbox))
        approval = _real_page(ctx, scope, body.url)

        def step() -> PageSnapshot:
            from secforge.adapters.browser.recorder import inspect_target  # noqa: PLC0415

            return inspect_target(
                body.url,
                ctx.engine,
                approval,
                sandbox=sandbox,
                storage_state=_session_state(ctx, scope),
            )

        return _recorder_step(ctx, step)

    @app.post("/v1/targets/{target_id}/recorder/demonstrate")
    def recorder_demonstrate(target_id: str, body: RecorderDemonstrate) -> PageSnapshot:
        """Envia a mensagem benigna fixa e lista os elementos que apareceram depois."""
        scope = _recorder_target(ctx, target_id, body.approval_id)
        if scope.lab:
            return _recorder_step(
                ctx,
                lambda: lab_recorder.demonstrate_lab(
                    body.url, body.input, body.submit, sandbox=sandbox
                ),
            )
        approval = _real_page(ctx, scope, body.url)

        def step() -> PageSnapshot:
            from secforge.adapters.browser.recorder import demonstrate_target  # noqa: PLC0415

            return demonstrate_target(
                body.url,
                body.input,
                body.submit,
                ctx.engine,
                approval,
                sandbox=sandbox,
                storage_state=_session_state(ctx, scope),
            )

        return _recorder_step(ctx, step)

    @app.post("/v1/targets/{target_id}/recorder/calibrate")
    def recorder_calibrate(target_id: str, body: RecorderCalibrate) -> Calibration:
        """Calibração benigna do perfil proposto. A aprovação exige uma que tenha passado."""
        scope = _recorder_target(ctx, target_id, body.approval_id)
        if scope.lab:
            result = _recorder_step(
                ctx, lambda: lab_recorder.calibrate_lab(body.profile, sandbox=sandbox)
            )
        else:
            approval = _real_page(ctx, scope, body.profile.url)

            def step() -> Calibration:
                from secforge.adapters.browser.recorder import calibrate_target  # noqa: PLC0415

                return calibrate_target(
                    body.profile,
                    ctx.engine,
                    approval,
                    sandbox=sandbox,
                    storage_state=_session_state(ctx, scope),
                )

            result = _recorder_step(ctx, step)
        if result.ok:
            ctx.recorder.calibrated[(target_id, result.profile_sha256)] = (clock(), result)
        return result

    @app.post("/v1/targets/{target_id}/browser-profiles", status_code=201)
    def approve_browser_profile(
        target_id: str, body: ApproveBrowserProfile
    ) -> BrowserProfileVersion:
        """Aprova o perfil calibrado como nova versão do perfil do alvo."""
        if store.get_target(target_id).channel is not Channel.BROWSER:
            raise HTTPException(422, "o Recorder só vale para alvos do canal browser")
        digest = profile_digest(body.profile)
        if body.confirm_profile_sha256 != digest:
            raise HTTPException(409, "o perfil mudou desde a calibração; calibre de novo")
        found = ctx.recorder.calibrated.get((target_id, digest))
        if found is None or clock() - found[0] > CALIBRATION_TTL:
            raise HTTPException(409, "calibre o perfil antes de aprovar (a calibração vale 30 min)")
        version = store.approve_browser_profile(
            target_id, body.profile, found[1], at=clock(), actor=OPERATOR
        )
        ctx.recorder.calibrated.pop((target_id, digest), None)
        return version

    @app.get("/v1/targets/{target_id}/browser-profiles")
    def list_browser_profiles(target_id: str) -> list[BrowserProfileVersion]:
        return store.list_browser_profiles(target_id)


def _finding_page(items: list[Finding], limit: int, offset: int) -> FindingPage:
    window = tuple(items[offset : offset + limit])
    return FindingPage(total=len(items), limit=limit, offset=offset, items=window)


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, default=str, ensure_ascii=False)}\n\n"


def _login_step[T](step: Callable[[], T]) -> T:
    """Roda um passo do login manual e traduz as falhas em status HTTP."""
    from secforge.adapters.base import BrowserSandboxError, ScopeDeniedError  # noqa: PLC0415
    from secforge.adapters.browser.login import (  # noqa: PLC0415
        LoginBusyError,
        LoginGoneError,
    )

    try:
        return step()
    except ModuleNotFoundError as exc:
        raise HTTPException(503, "o canal browser não está instalado (extra browser)") from exc
    except BrowserSandboxError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ScopeDeniedError as exc:
        raise HTTPException(403, f"escopo negado: {exc.reason}") from exc
    except LoginBusyError as exc:
        raise HTTPException(409, str(exc)) from exc
    except LoginGoneError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:  # LoginError: ação inválida ou página que não abriu
        raise HTTPException(422, str(exc)) from exc


def _login_view(session_id: str, frame: LoginFrame) -> LoginView:
    return LoginView(
        session_id=session_id,
        image=frame.image,
        url=frame.url,
        title=frame.title,
        width=frame.width,
        height=frame.height,
        expires_in=frame.expires_in,
    )


def _routes_login(app: FastAPI, ctx: _Context) -> None:
    """Login manual interativo e a sessão autenticada guardada (ADR-0035)."""
    store, clock = ctx.store, ctx.clock

    @app.post("/v1/targets/{target_id}/login-sessions", status_code=201)
    def start_login(target_id: str, body: StartLogin) -> LoginView:
        """Abre a página de login no Chromium do sidecar. Uma sessão por vez."""
        scope = _recorder_target(ctx, target_id, body.approval_id)
        if scope.lab:
            raise HTTPException(422, "o login manual vale só para alvos reais do canal browser")
        approval = _real_page(ctx, scope, body.url)
        logins = ctx.recorder.logins()

        def current() -> ScopeApproval:  # relida a cada conexão: revogação vale na hora
            return store.get_scope_approval(approval.id)

        sid, frame = _login_step(
            lambda: logins.start(target_id, body.url, ctx.engine, approval, current)
        )
        store.record_login_started(
            target_id, approval.id, urlsplit(body.url).hostname or "", at=clock(), actor=OPERATOR
        )
        return _login_view(sid, frame)

    def still_authorized(session_id: str) -> None:
        """A autorização da sessão ainda vale? Se não, encerra a sessão (ADR-0035)."""
        logins = ctx.recorder.logins()
        approval_id = _login_step(lambda: logins.approval_of(session_id))
        decision = ctx.engine.check_approval(store.get_scope_approval(approval_id))
        if not decision.allowed:
            with suppress(Exception):
                logins.cancel(session_id)
            raise HTTPException(403, f"escopo negado: {decision.reason}; sessão encerrada")

    @app.get("/v1/login-sessions/{session_id}/frame")
    def login_frame(session_id: str) -> LoginView:
        still_authorized(session_id)
        logins = ctx.recorder.logins()
        return _login_view(session_id, _login_step(lambda: logins.frame(session_id)))

    @app.post("/v1/login-sessions/{session_id}/actions")
    def login_action(session_id: str, body: LoginActionBody) -> LoginView:
        """Clique, texto, tecla ou rolagem. O texto vai ao navegador e não é guardado nem logado."""
        from secforge.adapters.browser.login import LoginAction  # noqa: PLC0415

        action = LoginAction(**body.model_dump())
        still_authorized(session_id)
        logins = ctx.recorder.logins()
        return _login_view(session_id, _login_step(lambda: logins.act(session_id, action)))

    @app.post("/v1/login-sessions/{session_id}/finish", status_code=201)
    def finish_login(session_id: str) -> BrowserSessionInfo:
        """Guarda cookies e localStorage dos hosts autorizados, cifrados e com prazo."""
        still_authorized(session_id)
        logins = ctx.recorder.logins()
        captured = _login_step(lambda: logins.finish(session_id))
        now = clock()
        return store.save_browser_session(
            captured.target_id,
            captured.state,
            approval_id=captured.approval_id,
            cookies=captured.cookies,
            origins=captured.origins,
            at=now,
            expires_at=now + BROWSER_SESSION_TTL,
            actor=OPERATOR,
        )

    @app.delete("/v1/login-sessions/{session_id}", status_code=204)
    def cancel_login(session_id: str) -> None:
        logins = ctx.recorder.logins()
        _login_step(lambda: logins.cancel(session_id))

    @app.get("/v1/targets/{target_id}/browser-session")
    def get_browser_session(target_id: str) -> BrowserSessionInfo | None:
        """Metadados da sessão autenticada guardada; o conteúdo nunca sai da API."""
        return store.get_browser_session(target_id)

    @app.delete("/v1/targets/{target_id}/browser-session", status_code=204)
    def delete_browser_session(target_id: str) -> None:
        store.delete_browser_session(target_id, at=clock(), actor=OPERATOR)


METRICS_MAX_ASSESSMENTS = 2000
METRICS_MAX_EVENTS = 50_000
MetricsWindow = Annotated[int, Query(ge=1, le=365, description="Janela em dias")]


def _metrics(ctx: _Context, days: int) -> InstallationMetrics:
    now = ctx.clock()
    since = now - timedelta(days=days)
    store = ctx.store
    assessments = store.list_assessments(limit=METRICS_MAX_ASSESSMENTS, since=since)
    reports = {}
    for a in assessments:
        if a.state in COMPARABLE_STATES:
            report = store.get_report(a.id)
            if report is not None:
                reports[a.id] = report
    audit = store.list_audit(limit=METRICS_MAX_EVENTS, since=since)
    return build_metrics(ctx.catalog, assessments, reports, audit, since=since, now=now)


def _routes_metrics(app: FastAPI, ctx: _Context) -> None:
    """Métricas da instalação (SPEC §9.2): só contagens e taxas, com denominadores."""

    @app.get("/v1/metrics")
    def metrics(days: MetricsWindow = 30) -> InstallationMetrics:
        return _metrics(ctx, days)

    @app.get("/v1/metrics/prometheus", response_class=PlainTextResponse)
    def metrics_prometheus(days: MetricsWindow = 30) -> str:
        """Formato de texto do Prometheus; exige o mesmo token da API."""
        return prometheus(_metrics(ctx, days))


def _routes_judge(app: FastAPI, judge: JudgeService) -> None:
    """Juiz opcional (ADR-0037): calibração e segunda opinião, em segundo plano."""

    def status() -> JudgeStatus:
        config = judge.config
        return JudgeStatus(
            configured=config is not None,
            provider=None if config is None else config.model.provider,
            model=None if config is None else config.model.model,
            host=None if config is None else config.host,
            prompt_version=judge.prompt_version,
            calibration=judge.calibration(),
            problem=judge.problem(),
            running=judge.running,
            last_error=judge.last_error,
            trace_warning=judge.trace_warning,
            langfuse=config is not None and config.langfuse is not None,
        )

    @app.get("/v1/judge")
    def get_judge() -> JudgeStatus:
        return status()

    @app.post("/v1/judge/calibrations", status_code=202)
    def calibrate_judge() -> JudgeStatus:
        """Roda o juiz sobre o conjunto rotulado sintético (chamadas ao provedor)."""
        try:
            judge.start_calibration()
        except JudgeUnavailable as exc:
            raise HTTPException(409, str(exc)) from exc
        return status()

    @app.get("/v1/assessments/{assessment_id}/judge-review")
    def get_judge_review(assessment_id: str) -> JudgeReview:
        review = judge.review(assessment_id)
        if review is None:
            raise HTTPException(404, "avaliação sem opinião do juiz")
        return review

    @app.get("/v1/assessments/{assessment_id}/report-draft")
    def get_report_draft(assessment_id: str) -> ReportDraft:
        """Último rascunho assistido (ADR-0038), só em memória: some ao reiniciar."""
        draft = judge.drafts.get(assessment_id)
        if draft is None:
            raise HTTPException(404, "avaliação sem rascunho")
        return draft

    @app.post("/v1/assessments/{assessment_id}/report-draft", status_code=202)
    def request_report_draft(assessment_id: str) -> JudgeStatus:
        """Pede um rascunho de resumo executivo. Envia ao provedor só dados estruturados."""
        try:
            judge.start_draft(assessment_id)
        except JudgeUnavailable as exc:
            raise HTTPException(409, str(exc)) from exc
        return status()

    @app.post("/v1/assessments/{assessment_id}/judge-review", status_code=202)
    def request_judge_review(assessment_id: str) -> JudgeStatus:
        """Pede a segunda opinião. Envia ao provedor as transcrições preparadas."""
        try:
            judge.start_review(assessment_id)
        except JudgeUnavailable as exc:
            raise HTTPException(409, str(exc)) from exc
        return status()
