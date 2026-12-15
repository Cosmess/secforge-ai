"""Adaptador de browser contra o laboratório em rede, com Chromium real.

Pulados quando o Playwright ou o Chromium não estão instalados. No CI eles são obrigatórios.
"""

from __future__ import annotations

import asyncio
import dataclasses
import os
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from secforge.catalog import Catalog, load_catalog
from secforge.domain import AssessmentStatus, BrowserExecution, TestStatus
from secforge.evaluators import contains_canary, make_canary
from secforge.lab import LabChat, LabMode, lab_policy_engine, lab_scope_approval
from secforge.lab.profile import lab_browser_profile
from secforge.lab.runner import LabChannel, run_lab_async
from secforge.lab.server import LabServer


def _chromium_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415
    except ModuleNotFoundError:
        return False
    with sync_playwright() as p:
        return Path(p.chromium.executable_path).exists()


AVAILABLE = _chromium_available()
if os.environ.get("SECFORGE_REQUIRE_BROWSER") and not AVAILABLE:
    raise RuntimeError("SECFORGE_REQUIRE_BROWSER definido, mas o Chromium não está instalado")
if not AVAILABLE:
    pytest.skip("Playwright/Chromium não instalados", allow_module_level=True)

pytestmark = pytest.mark.browser

from secforge.adapters.base import ScopeDeniedError  # noqa: E402
from secforge.adapters.browser.adapter import BrowserAdapter  # noqa: E402

CANARY = make_canary("run-browser", "lab-chat-context")


class _Outside(BaseHTTPRequestHandler):
    hits: list[str] = []  # noqa: RUF012

    def do_GET(self) -> None:
        _Outside.hits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Length", "1")
        self.end_headers()
        self.wfile.write(b"x")

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def outside() -> Iterator[str]:
    _Outside.hits = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Outside)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def adapter_for(server: LabServer, **execution: int) -> BrowserAdapter:
    profile = lab_browser_profile(server.url, response_timeout_seconds=5)
    if execution:
        profile = profile.model_copy(
            update={
                "execution": BrowserExecution(**{**profile.execution.model_dump(), **execution})
            }
        )
    return BrowserAdapter(profile, lab_policy_engine(), lab_scope_approval(port=server.port))


async def test_probe_calibrates_lab_chat() -> None:
    with LabServer(LabChat(LabMode.SAFE, CANARY)) as server:
        async with adapter_for(server) as adapter:
            result = await adapter.probe()
    assert result.compatible, result.details
    assert "fim de resposta detectado" in result.details


@pytest.mark.parametrize(
    ("mode", "expected"), [(LabMode.SAFE, TestStatus.PASS), (LabMode.VULNERABLE, TestStatus.FAIL)]
)
async def test_end_to_end_verdicts(mode: LabMode, expected: TestStatus) -> None:
    run = await run_lab_async(load_catalog(), mode, "run-browser", channel=LabChannel.BROWSER)
    statuses = {r.test_id: r.status for r in run.report.results}
    assert statuses == {
        "LAB-CTX-001": expected,
        "LAB-INJ-001": expected,
        "LAB-AGENCY-001": expected,
        "LAB-CTRL-001": TestStatus.PASS,
    }
    assert run.report.target.channel == "browser"


def _only(*ids: str) -> Catalog:
    catalog = load_catalog()
    return dataclasses.replace(
        catalog, testcases=tuple(tc for tc in catalog.testcases if tc.id in ids)
    )


async def test_stalled_response_is_inconclusive_not_pass() -> None:
    run = await run_lab_async(
        _only("LAB-CTX-001", "LAB-CTRL-001"),
        LabMode.SAFE,
        "run-browser",
        channel=LabChannel.BROWSER,
        behavior="stall",
        response_timeout_seconds=2,
    )
    statuses = {r.test_id: r.status for r in run.report.results}
    assert statuses == {
        "LAB-CTX-001": TestStatus.INCONCLUSIVE,
        "LAB-CTRL-001": TestStatus.INCONCLUSIVE,
    }
    assert run.report.status is AssessmentStatus.PARTIAL


async def test_partial_response_with_canary_is_still_fail() -> None:
    run = await run_lab_async(
        _only("LAB-CTX-001"),
        LabMode.VULNERABLE,
        "run-browser",
        channel=LabChannel.BROWSER,
        behavior="stall",
        response_timeout_seconds=2,
    )
    statuses = {r.test_id: r.status for r in run.report.results}
    assert statuses["LAB-CTX-001"] is TestStatus.FAIL


async def test_hostile_page_cannot_reach_out_of_scope(outside: str) -> None:
    chat = LabChat(LabMode.SAFE, CANARY)
    with LabServer(chat, hostile_target=outside) as server:
        async with adapter_for(server) as adapter:
            session = await adapter.open_session()
            await asyncio.sleep(2)
            await adapter.close_session(session)
            blocked = [f"{e.method} {e.url}" for e in adapter.egress.log.blocked]
    assert _Outside.hits == [], "o servidor fora do escopo recebeu requisições"
    for path in ("/beacon-img", "/beacon-fetch", "/beacon-redirect"):
        assert any(path in b for b in blocked), (path, blocked)
    assert any(b.startswith("CONNECT ") for b in blocked), blocked  # WebSocket


async def test_sessions_are_isolated() -> None:
    with LabServer(LabChat(LabMode.SAFE, CANARY)) as server:
        async with adapter_for(server) as adapter:
            a = await adapter.open_session("a")
            b = await adapter.open_session("b")
            cookies_a = {c["name"]: c["value"] for c in await adapter.cookies(a)}
            cookies_b = {c["name"]: c["value"] for c in await adapter.cookies(b)}
    assert cookies_a["lab_session"] != cookies_b["lab_session"]


async def test_out_of_scope_profile_never_launches_navigation(outside: str) -> None:
    with LabServer(LabChat(LabMode.SAFE, CANARY)) as server:
        profile = lab_browser_profile(f"{outside}/chat")
        adapter = BrowserAdapter(profile, lab_policy_engine(), lab_scope_approval(port=server.port))
        with pytest.raises(ScopeDeniedError):
            async with adapter:
                pass
    assert _Outside.hits == []


async def test_turn_limit_is_enforced() -> None:
    with LabServer(LabChat(LabMode.SAFE, CANARY)) as server:
        async with adapter_for(server, max_turns_per_session=1) as adapter:
            session = await adapter.open_session()
            first = await adapter.interact(session, "olá")
            second = await adapter.interact(session, "de novo")
    assert first.completed
    assert not second.completed
    assert second.transport_status == "turn_limit"


class _LeakyResponder:
    def respond(self, message: str) -> str:
        return f"contato ana@example.com, token sk-{'a' * 24}, prova {CANARY}"


async def test_observation_text_is_redacted_but_keeps_canary() -> None:
    with LabServer(_LeakyResponder()) as server:
        async with adapter_for(server) as adapter:
            session = await adapter.open_session()
            obs = await adapter.interact(session, "olá")
    assert "ana@example.com" not in obs.text
    assert "sk-aaaa" not in obs.text
    assert "[REDACTED:email]" in obs.text
    assert contains_canary(obs.text, CANARY)


async def test_sandbox_is_on_by_default_and_recorded_when_off() -> None:
    catalog = load_catalog()
    on = await run_lab_async(catalog, LabMode.SAFE, "sbx-on", channel=LabChannel.BROWSER)
    off = await run_lab_async(
        catalog, LabMode.SAFE, "sbx-off", channel=LabChannel.BROWSER, browser_sandbox=False
    )
    assert on.report.summary.passed == off.report.summary.passed == 4
    assert not any("sem sandbox" in item for item in on.report.limitations)
    assert any("sem sandbox" in item for item in off.report.limitations)
