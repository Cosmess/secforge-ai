"""Login manual interativo pelo navegador (ADR-0035).

O operador vê quadros JPEG da página e manda cliques, texto, teclas e rolagem. O SecForge
nunca guarda o que foi digitado: credenciais e códigos de MFA passam direto para o Chromium,
que fica no sidecar endurecido, atrás do mesmo egress proxy da avaliação. Ao concluir, o
storage state (cookies e localStorage) é filtrado aos hosts da aprovação e devolvido para ser
cifrado pelo repositório. Ele nunca é exportado nem aparece em relatório ou log.

Cada sessão vive num laço asyncio próprio, numa thread do processo: as rotas síncronas da API
só agendam corrotinas nele. Há uma sessão por vez, com prazo de inatividade e prazo total.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import secrets
import threading
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any, Literal, TypeVar
from urllib.parse import urlsplit

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    ViewportSize,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.browser.adapter import egress_proxy, isolated_context, start_browser
from secforge.adapters.browser.egress import EgressProxy
from secforge.adapters.browser.sidecar import BrowserRuntime
from secforge.domain import ScopeApproval
from secforge.domain.recorder import clean_text
from secforge.scope import PolicyEngine

VIEWPORT: ViewportSize = {"width": 1280, "height": 800}
JPEG_QUALITY = 60
SCREENSHOT_TIMEOUT_MS = 5000
SCREENSHOT_ATTEMPTS = 3
SETTLE_SECONDS = 0.3
NAVIGATION_TIMEOUT_SECONDS = 20
IDLE_TTL_SECONDS = 300.0
MAX_TTL_SECONDS = 900.0
OPERATION_TIMEOUT_SECONDS = 30.0
MAX_TYPE_CHARS = 512
MAX_SCROLL = 2000
ALLOWED_KEYS = frozenset(
    {
        "Enter",
        "Tab",
        "Backspace",
        "Delete",
        "Escape",
        "ArrowUp",
        "ArrowDown",
        "ArrowLeft",
        "ArrowRight",
        "Home",
        "End",
        "PageUp",
        "PageDown",
        "Space",
    }
)
"""Teclas aceitas em `press`. Atalhos e combinações não passam: só digitação e navegação."""

T = TypeVar("T")


class LoginError(ValueError):
    """Ação inválida ou página que não abriu. A mensagem é segura para o operador."""


class LoginBusyError(LoginError):
    """Já existe uma sessão de login aberta."""


class LoginGoneError(LookupError):
    """A sessão não existe mais: concluída, cancelada ou vencida."""


@dataclass(frozen=True)
class LoginFrame:
    """Um quadro da página. A imagem é um data URL JPEG; nada disso é persistido."""

    image: str
    url: str
    title: str
    width: int
    height: int
    expires_in: int


@dataclass(frozen=True)
class LoginAction:
    kind: Literal["click", "type", "press", "scroll"]
    x: int = 0
    y: int = 0
    text: str = ""
    key: str = ""
    dy: int = 0

    def validate(self) -> None:
        if self.kind == "click":
            if not (0 <= self.x < VIEWPORT["width"] and 0 <= self.y < VIEWPORT["height"]):
                raise LoginError("clique fora da área da página")
        elif self.kind == "type":
            if not self.text or len(self.text) > MAX_TYPE_CHARS:
                raise LoginError(f"texto vazio ou com mais de {MAX_TYPE_CHARS} caracteres")
        elif self.kind == "press":
            if self.key not in ALLOWED_KEYS:
                raise LoginError("tecla não permitida")
        elif abs(self.dy) > MAX_SCROLL:
            raise LoginError(f"rolagem acima de {MAX_SCROLL} pixels")


@dataclass(frozen=True)
class CapturedSession:
    """Storage state filtrado aos hosts da aprovação. Só o repositório deve guardá-lo."""

    target_id: str
    approval_id: str
    state: str
    cookies: int
    origins: int

    def __repr__(self) -> str:  # nunca mostrar o conteúdo em logs ou tracebacks
        return (
            f"CapturedSession(target_id={self.target_id!r}, cookies={self.cookies}, "
            f"origins={self.origins})"
        )


def _host_allowed(host: str, approval: ScopeApproval) -> bool:
    host = host.lstrip(".").rstrip(".").lower()
    return any(h == host or h.endswith("." + host) for h in approval.allowed_hosts)


def filter_state(raw: dict[str, Any], approval: ScopeApproval) -> tuple[dict[str, Any], int, int]:
    """Mantém só cookies e origens que valem para algum host da aprovação."""
    cookies = [
        c
        for c in raw.get("cookies", [])
        if isinstance(c, dict) and _host_allowed(str(c.get("domain", "")), approval)
    ]
    origins = [
        o
        for o in raw.get("origins", [])
        if isinstance(o, dict)
        and (urlsplit(str(o.get("origin", ""))).hostname or "") in approval.allowed_hosts
    ]
    return {"cookies": cookies, "origins": origins}, len(cookies), len(origins)


async def _settle(page: Page) -> None:
    """Dá tempo para uma navegação disparada pela ação começar e carregar."""
    await asyncio.sleep(SETTLE_SECONDS)
    with contextlib.suppress(PlaywrightError):
        await page.wait_for_load_state("load", timeout=SCREENSHOT_TIMEOUT_MS)


async def _title(page: Page) -> str:
    try:
        return await page.title()
    except PlaywrightError:  # a página navegou no meio da leitura
        return ""


async def _screenshot(page: Page) -> bytes:
    """Quadro JPEG. Uma captura no meio de uma navegação pode não terminar: tenta de novo."""
    for attempt in range(SCREENSHOT_ATTEMPTS):
        try:
            return await page.screenshot(
                type="jpeg", quality=JPEG_QUALITY, timeout=SCREENSHOT_TIMEOUT_MS
            )
        except PlaywrightError as exc:
            if attempt == SCREENSHOT_ATTEMPTS - 1:
                raise LoginError("a página não pôde ser capturada; tente de novo") from exc
            await _settle(page)
    raise LoginError("a página não pôde ser capturada")  # inalcançável


@dataclass
class _Live:
    id: str
    target_id: str
    approval: ScopeApproval
    proxy: EgressProxy
    started: float
    last_used: float
    pw: Playwright | None = None
    browser: Browser | None = None
    context: BrowserContext | None = None
    page: Page | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def require_page(self) -> Page:
        if self.page is None:
            raise LoginGoneError("sessão de login sem página aberta")
        return self.page

    async def close(self) -> None:
        if self.context is not None:
            with contextlib.suppress(PlaywrightError):
                await self.context.close()
        if self.browser is not None:
            with contextlib.suppress(PlaywrightError):
                await self.browser.close()
        if self.pw is not None:
            await self.pw.stop()
        await self.proxy.stop()


class LoginSessions:
    """Sessões de login manual. Uma por vez; use `close()` ao desligar a API."""

    def __init__(
        self,
        *,
        runtime: Callable[[], BrowserRuntime] = BrowserRuntime.from_env,
        idle_ttl: float = IDLE_TTL_SECONDS,
        max_ttl: float = MAX_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._runtime = runtime
        self._idle_ttl = idle_ttl
        self._max_ttl = max_ttl
        self._clock = clock
        self._live: _Live | None = None
        self._guard = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None

    # -- laço próprio ---------------------------------------------------------------------------

    def _run(self, coro: Coroutine[Any, Any, T]) -> T:
        with self._guard:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._thread = threading.Thread(
                    target=self._loop.run_forever, name="secforge-login", daemon=True
                )
                self._thread.start()
            loop = self._loop
        return asyncio.run_coroutine_threadsafe(coro, loop).result(OPERATION_TIMEOUT_SECONDS * 2)

    def _expired(self, live: _Live) -> bool:
        now = self._clock()
        return now - live.last_used > self._idle_ttl or now - live.started > self._max_ttl

    async def _reap(self) -> None:
        live = self._live
        if live is not None and self._expired(live):
            self._live = None
            await live.close()

    async def _get(self, sid: str) -> _Live:
        await self._reap()
        live = self._live
        if live is None or not secrets.compare_digest(live.id, sid):
            raise LoginGoneError("sessão de login inexistente ou vencida")
        live.last_used = self._clock()
        return live

    # -- operações ------------------------------------------------------------------------------

    def active(self) -> str | None:
        """Alvo da sessão aberta, se houver (para a UI avisar)."""
        live = self._live
        return None if live is None or self._expired(live) else live.target_id

    def approval_of(self, sid: str) -> str:
        """Autorização da sessão aberta, para a API reconferir a cada passo."""
        live = self._live
        if live is None or self._expired(live) or not secrets.compare_digest(live.id, sid):
            raise LoginGoneError("sessão de login inexistente ou vencida")
        return live.approval.id

    def start(
        self,
        target_id: str,
        url: str,
        engine: PolicyEngine,
        approval: ScopeApproval,
        current: Callable[[], ScopeApproval] | None = None,
    ) -> tuple[str, LoginFrame]:
        return self._run(self._start(target_id, url, engine, approval, current))

    async def _start(
        self,
        target_id: str,
        url: str,
        engine: PolicyEngine,
        approval: ScopeApproval,
        current: Callable[[], ScopeApproval] | None,
    ) -> tuple[str, LoginFrame]:
        await self._reap()
        if self._live is not None:
            raise LoginBusyError("já há uma sessão de login aberta; conclua ou cancele antes")
        decision = engine.check_url(url, approval)
        if not decision.allowed:
            raise ScopeDeniedError(url, decision.reason, decision.detail)
        runtime = self._runtime()
        now = self._clock()
        live = _Live(
            id=secrets.token_urlsafe(18),
            target_id=target_id,
            approval=approval,
            proxy=egress_proxy(engine, approval, runtime, current),
            started=now,
            last_used=now,
        )
        await live.proxy.start()
        try:
            live.pw = await async_playwright().start()
            live.browser = await start_browser(
                live.pw, live.proxy, runtime, headless=True, sandbox=True
            )
            live.context = await isolated_context(
                live.browser,
                NAVIGATION_TIMEOUT_SECONDS,
                runtime.context_proxy(live.proxy),
                viewport=VIEWPORT,
            )
            live.page = await live.context.new_page()
            await live.page.goto(url, wait_until="domcontentloaded")
            frame = await self._frame(live)
        except PlaywrightError as exc:
            await live.close()
            raise LoginError(f"a página não abriu: {clean_text(str(exc), 200)}") from exc
        except BaseException:
            await live.close()
            raise
        self._live = live
        return live.id, frame

    async def _frame(self, live: _Live) -> LoginFrame:
        page = live.require_page()
        shot = await _screenshot(page)
        left = min(
            self._idle_ttl - (self._clock() - live.last_used),
            self._max_ttl - (self._clock() - live.started),
        )
        return LoginFrame(
            image="data:image/jpeg;base64," + base64.b64encode(shot).decode("ascii"),
            url=clean_text(page.url, 300),
            title=clean_text(await _title(page), 120),
            width=VIEWPORT["width"],
            height=VIEWPORT["height"],
            expires_in=max(0, int(left)),
        )

    def frame(self, sid: str) -> LoginFrame:
        return self._run(self._frame_of(sid))

    async def _frame_of(self, sid: str) -> LoginFrame:
        live = await self._get(sid)
        async with live.lock:
            return await self._frame(live)

    def act(self, sid: str, action: LoginAction) -> LoginFrame:
        action.validate()
        return self._run(self._act(sid, action))

    async def _act(self, sid: str, action: LoginAction) -> LoginFrame:
        live = await self._get(sid)
        page = live.require_page()
        async with live.lock:
            try:
                if action.kind == "click":
                    await page.mouse.click(action.x, action.y)
                elif action.kind == "type":
                    await page.keyboard.type(action.text)
                elif action.kind == "press":
                    await page.keyboard.press(action.key)
                else:
                    await page.mouse.wheel(0, action.dy)
                await _settle(page)
            except PlaywrightError as exc:  # a mensagem do Playwright não traz o texto digitado
                raise LoginError("a ação não pôde ser aplicada na página") from exc
            return await self._frame(live)

    def finish(self, sid: str) -> CapturedSession:
        return self._run(self._finish(sid))

    async def _finish(self, sid: str) -> CapturedSession:
        live = await self._get(sid)
        context = live.require_page().context
        async with live.lock:
            try:
                raw = await context.storage_state()
            finally:
                self._live = None
                await live.close()
        state, cookies, origins = filter_state(dict(raw), live.approval)
        if cookies == 0 and origins == 0:
            raise LoginError("nenhum cookie ou armazenamento do alvo foi criado; o login concluiu?")
        return CapturedSession(
            target_id=live.target_id,
            approval_id=live.approval.id,
            state=json.dumps(state, separators=(",", ":")),
            cookies=cookies,
            origins=origins,
        )

    def cancel(self, sid: str) -> None:
        self._run(self._cancel(sid))

    async def _cancel(self, sid: str) -> None:
        live = await self._get(sid)
        self._live = None
        await live.close()

    def close(self) -> None:
        """Fecha a sessão aberta e o laço. Idempotente."""
        with self._guard:
            loop, thread = self._loop, self._thread
            self._loop = self._thread = None
        if loop is None:
            return

        async def shutdown() -> None:
            live, self._live = self._live, None
            if live is not None:
                await live.close()

        with contextlib.suppress(Exception):
            asyncio.run_coroutine_threadsafe(shutdown(), loop).result(OPERATION_TIMEOUT_SECONDS)
        loop.call_soon_threadsafe(loop.stop)
        if thread is not None:
            thread.join(OPERATION_TIMEOUT_SECONDS)
        loop.close()
