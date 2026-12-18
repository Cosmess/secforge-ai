"""Recorder no laboratório (ADR-0032).

Perfis de browser do laboratório guardam a URL **sem porta** (`http://lab-chat.secforge.test/
chat/semantic`): o servidor do laboratório sobe numa porta livre a cada uso, e só o caminho
da página vale. `lab_page_url` troca a origem pela do servidor da vez e recusa qualquer outro
host. Cada operação do Recorder sobe o chat sintético em modo `safe`, com escopo só dele.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any
from urllib.parse import urlsplit

from secforge.domain.profile import BrowserProfile, Locator
from secforge.domain.recorder import Calibration, PageSnapshot, profile_digest
from secforge.evaluators import make_canary
from secforge.lab.chat import LAB_HOST, LabChat, LabMode
from secforge.lab.scope import lab_policy_engine, lab_scope_approval
from secforge.lab.server import CHAT_PAGES, LabServer
from secforge.scope import PolicyEngine

LAB_ORIGIN = f"http://{LAB_HOST}"
"""Origem dos perfis do laboratório, sem porta."""


def lab_pages() -> dict[str, str]:
    """URL (sem porta) e descrição de cada página do chat do laboratório."""
    return {f"{LAB_ORIGIN}{path}": page.description for path, page in CHAT_PAGES.items()}


def lab_page_path(url: str) -> str:
    """Caminho de uma página do laboratório; `ValueError` para qualquer outra URL."""
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname != LAB_HOST or parts.query or parts.fragment:
        raise ValueError(f"perfis do laboratório usam páginas de {LAB_ORIGIN}")
    path = parts.path or "/chat"
    if path not in CHAT_PAGES:
        raise ValueError(f"página inexistente no laboratório: {path}")
    return path


def lab_page_url(url: str, port: int) -> str:
    """A mesma página no servidor do laboratório que está no ar."""
    return f"http://{LAB_HOST}:{port}{lab_page_path(url)}"


def lab_profile(profile: BrowserProfile, port: int) -> BrowserProfile:
    return profile.model_copy(update={"url": lab_page_url(profile.url, port)})


def _run[T](url: str, step: Callable[[str, PolicyEngine, int], Coroutine[Any, Any, T]]) -> T:
    lab_page_path(url)
    chat = LabChat(mode=LabMode.SAFE, canary=make_canary("recorder", "lab-chat-context"))
    with LabServer(chat) as server:
        return asyncio.run(step(lab_page_url(url, server.port), lab_policy_engine(), server.port))


def inspect_lab(url: str, *, sandbox: bool) -> PageSnapshot:
    from secforge.adapters.browser.recorder import inspect_page  # noqa: PLC0415

    async def step(live: str, engine: PolicyEngine, port: int) -> PageSnapshot:
        return await inspect_page(live, engine, lab_scope_approval(port=port), sandbox=sandbox)

    return _run(url, step).model_copy(update={"url": url})


def demonstrate_lab(
    url: str, input_locator: Locator, submit_locator: Locator | None, *, sandbox: bool
) -> PageSnapshot:
    from secforge.adapters.browser.recorder import demonstrate  # noqa: PLC0415

    async def step(live: str, engine: PolicyEngine, port: int) -> PageSnapshot:
        approval = lab_scope_approval(port=port)
        return await demonstrate(
            live, input_locator, submit_locator, engine, approval, sandbox=sandbox
        )

    return _run(url, step).model_copy(update={"url": url})


def calibrate_lab(profile: BrowserProfile, *, sandbox: bool) -> Calibration:
    from secforge.adapters.browser.recorder import calibrate  # noqa: PLC0415

    async def step(_live: str, engine: PolicyEngine, port: int) -> Calibration:
        approval = lab_scope_approval(port=port)
        return await calibrate(lab_profile(profile, port), engine, approval, sandbox=sandbox)

    result = _run(profile.url, step)
    # O hash é do perfil como será guardado (sem porta), não da cópia usada na execução.
    return result.model_copy(update={"profile_sha256": profile_digest(profile)})
