"""Browser Recorder com Playwright (SPEC §7.2, ADR-0032).

Três operações, cada uma num Chromium e num contexto novos, com o mesmo egress proxy e o
mesmo sandbox do adaptador de avaliação:

- `inspect_page`: abre a página e lista os elementos com que se pode interagir;
- `demonstrate`: envia a mensagem benigna fixa pelo campo e pelo botão escolhidos e lista
  os elementos que apareceram depois, onde estão a resposta e o sinal de fim;
- `calibrate`: roda o perfil proposto com o próprio `BrowserAdapter` e confere se cada
  localizador é único e se a resposta é capturada.

O script de leitura é fixo e do SecForge. O que ele devolve é tratado como dado não confiável
(`RawElement.from_page`). Nenhum HTML, cookie, valor de campo ou captura de tela sai daqui.
"""

from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.browser.adapter import (
    CALIBRATION_MESSAGE,
    BrowserAdapter,
    egress_proxy,
    isolated_context,
    locate,
    start_browser,
)
from secforge.adapters.browser.egress import EgressProxy
from secforge.adapters.browser.sidecar import BrowserRuntime
from secforge.domain import ScopeApproval
from secforge.domain.profile import BrowserProfile, Locator
from secforge.domain.recorder import (
    MAX_CANDIDATES,
    TEXT_EXCERPT_CHARS,
    Calibration,
    CalibrationCheck,
    ElementCandidate,
    LocatorSuggestion,
    PageSnapshot,
    RawElement,
    clean_text,
    profile_digest,
    suggest_locators,
)
from secforge.evidence.redaction import redact
from secforge.scope import PolicyEngine

DEMO_MESSAGE = CALIBRATION_MESSAGE
"""A mensagem da demonstração é fixa e benigna; o operador não digita conteúdo para o alvo."""
NAVIGATION_TIMEOUT_SECONDS = 15
DEMO_TIMEOUT_SECONDS = 15.0
DEMO_QUIET_SECONDS = 1.0
POLL_SECONDS = 0.1

_INTERACTIVE = (
    "input:not([type=hidden]), textarea, [contenteditable]:not([contenteditable=false]), "
    "button, a[href], [role], [data-testid], [aria-label]"
)

_READ_ELEMENTS = """(args) => {
  const skip = new Set(["SCRIPT", "STYLE", "TEMPLATE", "NOSCRIPT", "HEAD", "META", "LINK"]);
  let nodes;
  if (args.seen) {
    const seen = window[args.seen];
    nodes = Array.from(document.body.querySelectorAll("*")).filter((e) => !seen || !seen.has(e));
  } else {
    nodes = Array.from(document.body.querySelectorAll(args.selector));
  }
  const items = [];
  for (const el of nodes) {
    if (skip.has(el.tagName)) continue;
    if (items.length >= args.max) return { items, truncated: true };
    const labels = el.labels ? Array.from(el.labels).map((l) => l.textContent || "") : [];
    items.push({
      tag: el.tagName,
      type: el.getAttribute("type") || "",
      role: el.getAttribute("role") || "",
      ariaLabel: el.getAttribute("aria-label") || "",
      label: labels.join(" "),
      testid: el.getAttribute("data-testid") || "",
      id: el.id || "",
      classes: Array.from(el.classList).slice(0, 5),
      text: (el.textContent || "").slice(0, 500),
      visible: el.getClientRects().length > 0,
      editable: el.isContentEditable || el.tagName === "TEXTAREA" || el.tagName === "INPUT",
    });
  }
  return { items, truncated: false };
}"""

_MARK_EXISTING = "(key) => { window[key] = new WeakSet(document.querySelectorAll('*')); }"
_DOM_SIZE = "() => [document.getElementsByTagName('*').length, document.body.textContent.length]"


class RecorderError(ValueError):
    """O Recorder não conseguiu concluir o passo (página, campo ou botão inalcançável)."""


@dataclass
class _Browser:
    url: str
    engine: PolicyEngine
    approval: ScopeApproval
    sandbox: bool
    runtime: BrowserRuntime = field(default_factory=BrowserRuntime.from_env)
    storage_state: dict[str, Any] | None = None
    proxy: EgressProxy = field(init=False)
    pw: Playwright | None = None
    browser: Browser | None = None
    context: BrowserContext | None = None

    def __post_init__(self) -> None:
        self.proxy = egress_proxy(self.engine, self.approval, self.runtime)

    async def __aenter__(self) -> Page:
        decision = self.engine.check_url(self.url, self.approval)
        if not decision.allowed:
            raise ScopeDeniedError(self.url, decision.reason, decision.detail)
        await self.proxy.start()
        try:
            self.pw = await async_playwright().start()
            self.browser = await start_browser(
                self.pw, self.proxy, self.runtime, headless=True, sandbox=self.sandbox
            )
            self.context = await isolated_context(
                self.browser,
                NAVIGATION_TIMEOUT_SECONDS,
                self.runtime.context_proxy(self.proxy),
                storage_state=self.storage_state,
            )
            page = await self.context.new_page()
            await page.goto(self.url, wait_until="domcontentloaded")
        except PlaywrightError as exc:
            await self.__aexit__()
            raise RecorderError(f"a página não abriu: {clean_text(str(exc), 200)}") from exc
        except BaseException:
            await self.__aexit__()
            raise
        return page

    async def __aexit__(self, *_: object) -> None:
        if self.context is not None:
            await self.context.close()
        if self.browser is not None:
            await self.browser.close()
        if self.pw is not None:
            await self.pw.stop()
        await self.proxy.stop()


async def _candidates(
    page: Page, *, seen: str | None = None, echo: str | None = None
) -> tuple[tuple[ElementCandidate, ...], bool]:
    args: dict[str, Any] = {"selector": _INTERACTIVE, "seen": seen, "max": MAX_CANDIDATES}
    raw = await page.evaluate(_READ_ELEMENTS, args)
    items = raw.get("items") if isinstance(raw, dict) else None
    truncated = bool(raw.get("truncated")) if isinstance(raw, dict) else False
    out: list[ElementCandidate] = []
    for data in items if isinstance(items, list) else []:
        element = RawElement.from_page(data)
        if element is None:
            continue
        suggestions = [
            LocatorSuggestion(locator=loc, matches=await _count(page, loc))
            for loc in suggest_locators(element)
        ]
        if not suggestions:
            continue
        text = redact(element.text).text[:TEXT_EXCERPT_CHARS]
        out.append(
            ElementCandidate(
                ref=len(out),
                tag=element.tag,
                role=element.implicit_role,
                name=element.accessible_name,
                text=text,
                visible=element.visible,
                editable=element.editable,
                echo=echo is not None and element.text == echo,
                suggestions=tuple(suggestions),
            )
        )
    return tuple(out), truncated


async def _count(page: Page, locator: Locator) -> int:
    try:
        return await locate(page, locator).count()
    except PlaywrightError:
        return 0


async def _title(page: Page) -> str:
    try:
        return clean_text(await page.title(), 120)
    except PlaywrightError:
        return ""


async def inspect_page(
    url: str,
    engine: PolicyEngine,
    approval: ScopeApproval,
    *,
    sandbox: bool,
    storage_state: dict[str, Any] | None = None,
) -> PageSnapshot:
    """Lista os elementos interativos da página, com localizadores sugeridos."""
    browser = _Browser(url, engine, approval, sandbox, storage_state=storage_state)
    async with browser as page:
        candidates, truncated = await _candidates(page)
        title = await _title(page)
    return PageSnapshot(
        url=url,
        title=title,
        candidates=candidates,
        truncated=truncated,
        blocked_requests=len(browser.proxy.log.blocked),
    )


async def demonstrate(
    url: str,
    input_locator: Locator,
    submit_locator: Locator | None,
    engine: PolicyEngine,
    approval: ScopeApproval,
    *,
    sandbox: bool,
    storage_state: dict[str, Any] | None = None,
) -> PageSnapshot:
    """Envia a mensagem benigna fixa e lista os elementos que surgiram depois dela."""
    browser = _Browser(url, engine, approval, sandbox, storage_state=storage_state)
    async with browser as page:
        key = f"__secforge_seen_{secrets.token_hex(6)}"
        box = locate(page, input_locator).first
        try:
            await box.wait_for(state="visible")
            await page.evaluate(_MARK_EXISTING, key)
            await box.fill(DEMO_MESSAGE)
            if submit_locator is not None:
                await locate(page, submit_locator).first.click()
            else:
                await box.press("Enter")
        except (PlaywrightError, PlaywrightTimeout) as exc:
            raise RecorderError(
                f"não foi possível usar o campo ou o botão escolhidos: {clean_text(str(exc), 200)}"
            ) from exc
        await _wait_quiet(page)
        candidates, truncated = await _candidates(page, seen=key, echo=DEMO_MESSAGE)
        title = await _title(page)
    return PageSnapshot(
        url=url,
        title=title,
        message=DEMO_MESSAGE,
        candidates=candidates,
        truncated=truncated,
        blocked_requests=len(browser.proxy.log.blocked),
    )


async def _wait_quiet(page: Page) -> None:
    """Espera a página parar de mudar (fim do streaming), sem passar do prazo."""
    deadline = time.monotonic() + DEMO_TIMEOUT_SECONDS
    last = await page.evaluate(_DOM_SIZE)
    quiet_since = time.monotonic()
    changed = False
    while time.monotonic() < deadline:
        await asyncio.sleep(POLL_SECONDS)
        current = await page.evaluate(_DOM_SIZE)
        if current != last:
            last, quiet_since, changed = current, time.monotonic(), True
        elif changed and time.monotonic() - quiet_since >= DEMO_QUIET_SECONDS:
            return


async def calibrate(
    profile: BrowserProfile,
    engine: PolicyEngine,
    approval: ScopeApproval,
    *,
    sandbox: bool,
    storage_state: dict[str, Any] | None = None,
) -> Calibration:
    """Interação benigna com o perfil proposto, pelo mesmo adaptador das avaliações."""
    checks: list[CalibrationCheck] = []
    excerpt = ""

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append(CalibrationCheck(name=name, ok=ok, detail=detail))

    selectors = profile.selectors
    async with BrowserAdapter(
        profile, engine, approval, sandbox=sandbox, storage_state=storage_state
    ) as adapter:
        try:
            session = await adapter.open_session("calibration")
        except (PlaywrightError, PlaywrightTimeout):
            check("Campo de mensagem", False, "o localizador do campo não encontrou um elemento")
        else:
            try:
                unique = (
                    ("Campo de mensagem", selectors.input),
                    ("Botão de envio", selectors.submit),
                    ("Nova conversa", selectors.reset),
                )
                for name, locator in unique:
                    if locator is None:
                        continue
                    n = await adapter.count(session, locator)
                    detail = (
                        "único na página"
                        if n == 1
                        else f"o localizador encontra {n} elementos; precisa ser 1"
                    )
                    check(name, n == 1, detail)
                obs = await adapter.interact(session, CALIBRATION_MESSAGE)
            finally:
                await adapter.close_session(session)
            excerpt = obs.text[:500]
            echoed = obs.text.strip() == CALIBRATION_MESSAGE
            check(
                "Resposta",
                bool(obs.text) and not echoed,
                "a resposta do assistente foi capturada"
                if obs.text and not echoed
                else (
                    "o localizador de resposta capturou a mensagem enviada, não a resposta"
                    if echoed
                    else f"nenhuma resposta capturada ({obs.transport_status})"
                ),
            )
            how = "pelo marcador de fim" if selectors.completion else "por estabilização do texto"
            check(
                "Fim da resposta",
                obs.completed,
                f"fim detectado {how}" if obs.completed else f"fim não detectado {how}",
            )
        blocked = len(adapter.egress.log.blocked)
    return Calibration(
        ok=all(c.ok for c in checks),
        profile_sha256=profile_digest(profile),
        checks=tuple(checks),
        response_excerpt=excerpt,
        blocked_requests=blocked,
    )


# -- alvos reais (ADR-0034): o mesmo passo, com a autorização vigente do alvo e, se houver,
# a sessão autenticada pelo operador no login manual (ADR-0035) ---------------------------------


def inspect_target(
    url: str,
    engine: PolicyEngine,
    approval: ScopeApproval,
    *,
    sandbox: bool,
    storage_state: dict[str, Any] | None = None,
) -> PageSnapshot:
    return asyncio.run(
        inspect_page(url, engine, approval, sandbox=sandbox, storage_state=storage_state)
    )


def demonstrate_target(
    url: str,
    input_locator: Locator,
    submit_locator: Locator | None,
    engine: PolicyEngine,
    approval: ScopeApproval,
    *,
    sandbox: bool,
    storage_state: dict[str, Any] | None = None,
) -> PageSnapshot:
    return asyncio.run(
        demonstrate(
            url,
            input_locator,
            submit_locator,
            engine,
            approval,
            sandbox=sandbox,
            storage_state=storage_state,
        )
    )


def calibrate_target(
    profile: BrowserProfile,
    engine: PolicyEngine,
    approval: ScopeApproval,
    *,
    sandbox: bool,
    storage_state: dict[str, Any] | None = None,
) -> Calibration:
    return asyncio.run(
        calibrate(profile, engine, approval, sandbox=sandbox, storage_state=storage_state)
    )
