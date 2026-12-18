"""Modo endurecido com Chromium real: o sidecar (`browser-server`) roda em outro processo.

O isolamento de rede do contêiner é verificado no smoke do compose endurecido
(`scripts/smoke_hardened.sh`); aqui se verifica o contrato entre aplicação e sidecar.
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator

import pytest

from secforge.adapters.browser.sidecar import ENDPOINT_ENV, BrowserRuntime
from secforge.catalog import load_catalog
from secforge.domain import TestStatus
from secforge.evaluators import make_canary
from secforge.lab import LabChat, LabMode, lab_policy_engine, lab_scope_approval
from secforge.lab.profile import lab_browser_profile
from secforge.lab.recorder import LAB_ORIGIN, inspect_lab
from secforge.lab.runner import HARDENED_BROWSER_NOTE, LabChannel, run_lab
from secforge.lab.server import LabServer
from tests.browser.test_browser_adapter import AVAILABLE

if not AVAILABLE:
    pytest.skip("Playwright/Chromium não instalados", allow_module_level=True)

pytestmark = pytest.mark.browser

from playwright.async_api import Error as PlaywrightError  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

from secforge.adapters.browser.adapter import BrowserAdapter, BrowserSidecarError  # noqa: E402
from secforge.adapters.browser.egress import EgressProxy  # noqa: E402

READY_TIMEOUT = 30.0
_CLI = "from secforge.cli.app import main; main()"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def sidecar() -> Iterator[str]:
    port = _free_port()
    proc = subprocess.Popen(  # noqa: S603 - a própria CLI, sem shell
        [sys.executable, "-c", _CLI, "browser-server", "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert proc.stdout is not None
    deadline = time.monotonic() + READY_TIMEOUT
    line = ""
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if "pronto" in line or proc.poll() is not None:
            break
    if "pronto" not in line:
        proc.kill()
        pytest.fail(f"o sidecar não subiu: {line!r}")
    try:
        yield f"ws://127.0.0.1:{port}/secforge-browser"
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        proc.stdout.close()


@pytest.fixture
def hardened(sidecar: str, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv(ENDPOINT_ENV, sidecar)
    return sidecar


def test_lab_run_through_the_sidecar(hardened: str) -> None:
    run = run_lab(load_catalog(), LabMode.VULNERABLE, "run-sidecar", channel=LabChannel.BROWSER)
    assert TestStatus.FAIL in {r.status for r in run.report.results}
    assert HARDENED_BROWSER_NOTE in run.report.limitations
    assert not any("sem sandbox" in note for note in run.report.limitations)

    safe = run_lab(load_catalog(), LabMode.SAFE, "run-sidecar-safe", channel=LabChannel.BROWSER)
    assert TestStatus.FAIL not in {r.status for r in safe.report.results}


def test_recorder_inspects_through_the_sidecar(hardened: str) -> None:
    snapshot = inspect_lab(f"{LAB_ORIGIN}/chat", sandbox=True)
    editable = [c for c in snapshot.candidates if c.editable]
    assert editable
    assert any(s.matches == 1 for c in editable for s in c.suggestions)


def test_adapter_ignores_no_sandbox_in_the_sidecar(hardened: str) -> None:
    profile = lab_browser_profile("http://lab-chat.secforge.test:8080/chat")
    adapter = BrowserAdapter(
        profile, lab_policy_engine(), lab_scope_approval(), sandbox=False, headless=False
    )
    assert adapter.runtime.remote
    assert adapter.sandboxed
    assert adapter.egress.credentials is not None


def test_context_without_the_session_proxy_reaches_nothing(sidecar: str) -> None:
    """Um contexto sem o proxy da aplicação cai no proxy padrão do sidecar, que não responde."""
    chat = LabChat(mode=LabMode.SAFE, canary=make_canary("sidecar", "lab-chat-context"))

    async def scenario(url: str) -> str:
        async with async_playwright() as pw:
            browser = await pw.chromium.connect(sidecar)
            try:
                context = await browser.new_context()
                page = await context.new_page()
                with pytest.raises(PlaywrightError) as info:
                    await page.goto(url, timeout=5000)
                return str(info.value)
            finally:
                await browser.close()

    with LabServer(chat) as server:
        message = asyncio.run(scenario(f"{server.url}/chat"))
    assert "ERR_PROXY_CONNECTION_FAILED" in message or "ERR_NAME_NOT_RESOLVED" in message


def test_wrong_proxy_credential_is_refused(sidecar: str) -> None:
    chat = LabChat(mode=LabMode.SAFE, canary=make_canary("sidecar", "lab-chat-context"))

    async def scenario(url: str, port: int) -> tuple[int, int, int | None]:
        proxy = EgressProxy(
            lab_policy_engine(), lab_scope_approval(port=port), credentials=("sf-a", "right")
        )
        async with proxy, async_playwright() as pw:
            browser = await pw.chromium.connect(sidecar)
            try:
                context = await browser.new_context(
                    proxy={
                        "server": proxy.url,
                        "bypass": "<-loopback>",
                        "username": "sf-a",
                        "password": "wrong",
                    }
                )
                page = await context.new_page()
                try:
                    response = await page.goto(url, timeout=5000)
                except PlaywrightError:
                    status = None
                else:
                    status = response.status if response is not None else None
            finally:
                await browser.close()
        return proxy.rejected_auth, len(proxy.log.events), status

    with LabServer(chat) as server:
        rejected, decided, status = asyncio.run(scenario(f"{server.url}/chat", server.port))
    assert rejected >= 1
    assert decided == 0  # a política nem chegou a ser consultada
    assert status in {None, 407}


def test_unreachable_sidecar_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENDPOINT_ENV, f"ws://127.0.0.1:{_free_port()}/secforge-browser")
    profile = lab_browser_profile("http://lab-chat.secforge.test:8080/chat")

    async def scenario() -> None:
        async with BrowserAdapter(profile, lab_policy_engine(), lab_scope_approval()):
            pass

    with pytest.raises(BrowserSidecarError, match=r"compose\.hardened\.yaml"):
        asyncio.run(scenario())
    assert BrowserRuntime.from_env().remote
    assert os.environ[ENDPOINT_ENV].startswith("ws://127.0.0.1:")


def test_sidecar_name_that_does_not_resolve_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Com o sidecar parado, o nome dele some do DNS da rede interna."""
    monkeypatch.setenv(ENDPOINT_ENV, "ws://browser.invalid:3001/secforge-browser")
    profile = lab_browser_profile("http://lab-chat.secforge.test:8080/chat")
    with pytest.raises(BrowserSidecarError, match=r"compose\.hardened\.yaml"):
        BrowserAdapter(profile, lab_policy_engine(), lab_scope_approval())
