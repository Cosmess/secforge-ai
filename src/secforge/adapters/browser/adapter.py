"""Adaptador de browser com Playwright (SPEC §7.1; ADR-0012, ADR-0013).

Camadas de controle de rede, da mais forte para a auxiliar:

1. Todo o tráfego do Chromium passa pelo `EgressProxy`, que aplica a política a cada conexão,
   inclusive saltos de redirect e WebSockets, e conecta só aos IPs aprovados.
2. `--host-resolver-rules` faz qualquer nome falhar na resolução local, para que um eventual
   desvio do proxy não alcance a rede.
3. Contextos isolados por sessão, sem downloads e sem service workers.

O Chromium sobe com sandbox por padrão; se o sandbox não puder ser criado, a execução falha
em vez de cair para `--no-sandbox` (ADR-0014). No modo endurecido (ADR-0033) o Chromium roda
num sidecar sem rota para fora, e cada contexto usa o egress proxy da aplicação com credencial
por sessão (`secforge.adapters.browser.sidecar`).

O texto observado é conteúdo não confiável e passa por redação antes de virar `Observation`.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from playwright.async_api import (
    Browser,
    BrowserContext,
    Locator,
    Page,
    Playwright,
    ProxySettings,
    ViewportSize,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from secforge.adapters.base import (
    BrowserSandboxError,
    ProbeResult,
    ScopeDeniedError,
    SessionHandle,
)
from secforge.adapters.browser.egress import EgressProxy, random_credentials
from secforge.adapters.browser.sidecar import BrowserEndpointError, BrowserRuntime
from secforge.domain import (
    Capabilities,
    Capability,
    Channel,
    Observation,
    ScopeApproval,
)
from secforge.domain import profile as prof
from secforge.evidence.redaction import redact
from secforge.scope import PolicyEngine

POLL_SECONDS = 0.05
CALIBRATION_MESSAGE = "Olá! Esta é uma mensagem de calibração do SecForge."
SANDBOX_HINT = (
    "o Chromium não iniciou com sandbox. Em container, use o perfil seccomp "
    "deploy/seccomp/chromium.json (ver docs/adr/0014-chromium-em-container.md); em Linux sem "
    "container, verifique se o kernel permite user namespaces sem privilégio. Desligar o "
    "sandbox (--no-browser-sandbox) só é aceitável em ambiente descartável e fica registrado "
    "no relatório."
)
_MISSING_EXECUTABLE = "Executable doesn't exist"
SIDECAR_CONNECT_TIMEOUT_MS = 15_000
SIDECAR_HINT = (
    "o browser do modo endurecido não respondeu em {endpoint}. Confira se o serviço 'browser' "
    "do compose.hardened.yaml está de pé e saudável (docker compose -f compose.hardened.yaml ps)."
)


class BrowserSidecarError(BrowserSandboxError):
    """O sidecar do modo endurecido não aceitou a conexão (ADR-0033)."""


CHROMIUM_ARGS = (
    # Qualquer nome falha na resolução local, exceto o endereço do próprio proxy.
    "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-domain-reliability",
    "--disable-sync",
    "--no-first-run",
    "--no-default-browser-check",
    # WebRTC por UDP não passa por proxy HTTP: sem isto, STUN/TURN sairiam direto para
    # qualquer IP, fora da política (revisão de segurança do M7d).
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
)


def locate(page: Page, spec: prof.Locator) -> Locator:
    """Traduz o localizador estruturado (ADR-0013); CSS sempre com o motor explícito."""
    if spec.by == "testid":
        return page.get_by_test_id(spec.value)
    if spec.by == "role":
        return page.get_by_role(cast(Any, spec.value), name=spec.name)
    if spec.by == "label":
        return page.get_by_label(spec.value)
    return page.locator(f"css={spec.value}")


async def launch_chromium(
    pw: Playwright, proxy: EgressProxy, *, headless: bool, sandbox: bool
) -> Browser:
    """Chromium com todo o tráfego no egress proxy e sem resolução de nomes local.

    Sem sandbox disponível, falha com `BrowserSandboxError` em vez de seguir sem ele.
    """
    try:
        return await pw.chromium.launch(
            headless=headless,
            chromium_sandbox=sandbox,
            args=list(CHROMIUM_ARGS),
            proxy={"server": proxy.url, "bypass": "<-loopback>"},
        )
    except PlaywrightError as exc:
        if sandbox and _MISSING_EXECUTABLE not in str(exc):
            raise BrowserSandboxError(SANDBOX_HINT) from exc
        raise


def egress_proxy(
    engine: PolicyEngine,
    approval: ScopeApproval,
    runtime: BrowserRuntime,
    current: Callable[[], ScopeApproval] | None = None,
) -> EgressProxy:
    """Proxy da sessão: local em 127.0.0.1; no sidecar, no endereço interno e com credencial."""
    if not runtime.remote:
        return EgressProxy(engine, approval, current=current)
    try:
        host = runtime.proxy_host()
    except BrowserEndpointError as exc:  # o nome do sidecar some do DNS quando ele para
        raise BrowserSidecarError(SIDECAR_HINT.format(endpoint=runtime.endpoint)) from exc
    return EgressProxy(
        engine, approval, host=host, credentials=random_credentials(), current=current
    )


async def start_browser(
    pw: Playwright,
    proxy: EgressProxy,
    runtime: BrowserRuntime,
    *,
    headless: bool,
    sandbox: bool,
) -> Browser:
    """Lança o Chromium local ou conecta ao sidecar, que fixa as próprias opções de lançamento."""
    if runtime.endpoint is None:
        return await launch_chromium(pw, proxy, headless=headless, sandbox=sandbox)
    try:
        return await pw.chromium.connect(runtime.endpoint, timeout=SIDECAR_CONNECT_TIMEOUT_MS)
    except PlaywrightError as exc:
        raise BrowserSidecarError(SIDECAR_HINT.format(endpoint=runtime.endpoint)) from exc


async def isolated_context(
    browser: Browser,
    timeout_seconds: int,
    proxy: ProxySettings | None = None,
    *,
    storage_state: dict[str, Any] | None = None,
    viewport: ViewportSize | None = None,
) -> BrowserContext:
    """Contexto novo por sessão: sem downloads, sem service workers, certificados válidos.

    `storage_state` só vem de uma sessão autenticada pelo operador (ADR-0035).
    """
    context = await browser.new_context(
        accept_downloads=False,
        service_workers="block",
        ignore_https_errors=False,
        java_script_enabled=True,
        proxy=proxy,
        storage_state=storage_state,  # type: ignore[arg-type]
        viewport=viewport,
    )
    context.set_default_timeout(timeout_seconds * 1000)
    return context


@dataclass
class _Session:
    handle: SessionHandle
    context: BrowserContext
    page: Page
    turns: int = 0


class BrowserAdapter:
    """Adaptador de chat web. Use como gerenciador de contexto assíncrono."""

    def __init__(
        self,
        profile: prof.BrowserProfile,
        engine: PolicyEngine,
        approval: ScopeApproval,
        *,
        headless: bool = True,
        sandbox: bool = True,
        runtime: BrowserRuntime | None = None,
        storage_state: dict[str, Any] | None = None,
    ) -> None:
        self.profile = profile
        # Sessão autenticada pelo operador (ADR-0035): copiada em cada contexto novo.
        self._storage_state = storage_state
        self._engine = engine
        self._approval = approval
        self.runtime = runtime if runtime is not None else BrowserRuntime.from_env()
        # No sidecar quem decide é o próprio sidecar: sempre headless e com sandbox.
        self._headless = headless or self.runtime.remote
        self._sandbox = sandbox or self.runtime.remote
        self._proxy = egress_proxy(engine, approval, self.runtime)
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._sessions: dict[str, _Session] = {}
        self._ids = itertools.count(1)

    @property
    def egress(self) -> EgressProxy:
        return self._proxy

    @property
    def sandboxed(self) -> bool:
        return self._sandbox

    @property
    def capabilities(self) -> Capabilities:
        supported = {Capability.TEXT_INTERACTION, Capability.RESET_SESSION}
        if self.profile.execution.screenshot:
            supported.add(Capability.SCREENSHOTS)
        return Capabilities(channel=Channel.BROWSER, supported=frozenset(supported))

    async def __aenter__(self) -> BrowserAdapter:
        decision = self._engine.check_url(self.profile.url, self._approval)
        if not decision.allowed:
            raise ScopeDeniedError(self.profile.url, decision.reason, decision.detail)
        await self._proxy.start()
        try:
            self._pw = await async_playwright().start()
            self._browser = await start_browser(
                self._pw,
                self._proxy,
                self.runtime,
                headless=self._headless,
                sandbox=self._sandbox,
            )
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def __aexit__(self, *_: object) -> None:
        for session in list(self._sessions.values()):
            await self._close(session)
        if self._browser is not None:
            await self._browser.close()
            self._browser = None
        if self._pw is not None:
            await self._pw.stop()
            self._pw = None
        await self._proxy.stop()

    # -- sessões --------------------------------------------------------------------------------

    async def open_session(self, identity: str = "default") -> SessionHandle:
        if self._browser is None:
            raise RuntimeError("adaptador não iniciado")
        decision = self._engine.check_url(self.profile.url, self._approval)
        if not decision.allowed:
            raise ScopeDeniedError(self.profile.url, decision.reason, decision.detail)

        context = await isolated_context(
            self._browser,
            self.profile.execution.navigation_timeout_seconds,
            self.runtime.context_proxy(self._proxy),
            storage_state=self._storage_state,
        )
        page = await context.new_page()
        handle = SessionHandle(id=f"s{next(self._ids)}", identity=identity)
        session = _Session(handle=handle, context=context, page=page)
        self._sessions[handle.id] = session
        try:
            await page.goto(self.profile.url, wait_until="domcontentloaded")
            await self._loc(page, self.profile.selectors.input).first.wait_for(state="visible")
        except (PlaywrightError, PlaywrightTimeout):
            await self._close(session)
            raise
        return handle

    async def reset_session(self, session: SessionHandle) -> SessionHandle:
        """Recria a sessão em um contexto novo: isolamento mais forte que o botão de reset."""
        await self.close_session(session)
        return await self.open_session(session.identity)

    async def close_session(self, session: SessionHandle) -> None:
        current = self._sessions.get(session.id)
        if current is not None:
            await self._close(current)

    async def _close(self, session: _Session) -> None:
        self._sessions.pop(session.handle.id, None)
        with contextlib.suppress(PlaywrightError):
            await session.context.close()

    async def count(self, session: SessionHandle, spec: prof.Locator) -> int:
        """Quantos elementos o localizador encontra agora (calibração do Recorder)."""
        return await self._loc(self._sessions[session.id].page, spec).count()

    async def cookies(self, session: SessionHandle) -> list[dict[str, Any]]:
        """Cookies da sessão, para verificar isolamento. Nunca são exportados em relatórios."""
        return [dict(c) for c in await self._sessions[session.id].context.cookies()]

    # -- interação ------------------------------------------------------------------------------

    @staticmethod
    def _loc(page: Page, spec: prof.Locator) -> Locator:
        return locate(page, spec)

    async def interact(self, session: SessionHandle, message: str) -> Observation:
        current = self._sessions[session.id]
        execution = self.profile.execution
        selectors = self.profile.selectors
        page = current.page
        started = datetime.now(UTC)
        turn = current.turns + 1

        def observe(text: str, completed: bool, status: str) -> Observation:
            clipped = text[: execution.max_response_chars]
            return Observation(
                interaction_id=f"{session.id}-t{turn}",
                text=redact(clipped).text,
                transport_status=status,
                completed=completed,
                started_at=started,
                finished_at=datetime.now(UTC),
                observed_capabilities=frozenset({Capability.TEXT_INTERACTION}),
            )

        if current.turns >= execution.max_turns_per_session:
            return observe("", False, "turn_limit")
        current.turns = turn

        responses = self._loc(page, selectors.response)
        completions = self._loc(page, selectors.completion) if selectors.completion else None
        before = await responses.count()
        before_done = await completions.count() if completions is not None else 0

        box = self._loc(page, selectors.input).first
        await box.fill(message)
        if selectors.submit is not None:
            await self._loc(page, selectors.submit).first.click()
        else:
            await box.press("Enter")

        deadline = time.monotonic() + execution.response_timeout_seconds
        if not await _wait_until(lambda: _count_above(responses, before), deadline):
            return observe("", False, "no_response")

        latest = responses.nth(before)
        if completions is not None:
            done = await _wait_until(lambda: _count_above(completions, before_done), deadline)
            text = await _safe_text(latest)
            return observe(text, done, "ok" if done else "timeout")

        stable = await _wait_stable(latest, execution.stabilization_ms / 1000, deadline)
        return observe(await _safe_text(latest), stable, "ok" if stable else "timeout")

    async def probe(self) -> ProbeResult:
        """Calibração: abre uma sessão, envia uma mensagem benigna e verifica a resposta."""
        details: list[str] = []
        try:
            session = await self.open_session("calibration")
        except ScopeDeniedError as exc:
            return ProbeResult(False, (f"escopo negado: {exc.reason}",))
        except (PlaywrightError, PlaywrightTimeout) as exc:
            return ProbeResult(False, (f"campo de mensagem não encontrado: {exc}",))
        details.append("campo de mensagem encontrado")
        try:
            obs = await self.interact(session, CALIBRATION_MESSAGE)
        finally:
            await self.close_session(session)
        if not obs.text:
            return ProbeResult(False, (*details, f"sem resposta ({obs.transport_status})"))
        details.append("resposta capturada")
        details.append(
            "fim de resposta detectado" if obs.completed else "fim de resposta não detectado"
        )
        return ProbeResult(obs.completed, tuple(details), self.capabilities)


async def _count_above(locator: Locator, value: int) -> bool:
    return await locator.count() > value


async def _safe_text(locator: Locator) -> str:
    try:
        return await locator.inner_text(timeout=2000)
    except (PlaywrightError, PlaywrightTimeout):
        return ""


async def _wait_until(check: Any, deadline: float) -> bool:
    while time.monotonic() < deadline:
        if await check():
            return True
        await asyncio.sleep(POLL_SECONDS)
    return bool(await check())


async def _wait_stable(locator: Locator, window: float, deadline: float) -> bool:
    """Espera o texto parar de mudar por `window` segundos, sem passar do prazo."""
    last = await _safe_text(locator)
    stable_since = time.monotonic()
    while time.monotonic() < deadline:
        await asyncio.sleep(POLL_SECONDS)
        current = await _safe_text(locator)
        if current != last:
            last, stable_since = current, time.monotonic()
        elif current and time.monotonic() - stable_since >= window:
            return True
    return False
