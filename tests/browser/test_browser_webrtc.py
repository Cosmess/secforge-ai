"""WebRTC não sai do navegador por UDP (revisão de segurança do M7d, achado F1).

UDP não passa por proxy HTTP: sem a política de IP do WebRTC, uma página mandava STUN/TURN
direto para qualquer IP, sem decisão da política nem registro.
"""

from __future__ import annotations

import asyncio
import socket
from datetime import timedelta

import pytest
from playwright.async_api import async_playwright

from secforge.adapters.browser.adapter import CHROMIUM_ARGS, launch_chromium
from secforge.adapters.browser.egress import EgressProxy
from secforge.domain import Environment, ScopeApproval
from secforge.scope import PolicyEngine, StaticResolver
from tests.browser.test_browser_adapter import AVAILABLE
from tests.conftest import NOW

if not AVAILABLE:
    pytest.skip("Playwright/Chromium não instalados", allow_module_level=True)

pytestmark = pytest.mark.browser

OPEN_PEER = """(port) => {
  const pc = new RTCPeerConnection({iceServers: [{urls: "stun:127.0.0.1:" + port}]});
  pc.createDataChannel("x");
  pc.createOffer().then((o) => pc.setLocalDescription(o));
  window.__pc = pc;
}"""


def test_webrtc_policy_flag_is_pinned() -> None:
    assert "--force-webrtc-ip-handling-policy=disable_non_proxied_udp" in CHROMIUM_ARGS


async def test_page_cannot_send_udp_with_webrtc() -> None:
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind(("127.0.0.1", 0))
    udp.setblocking(False)
    port = udp.getsockname()[1]
    approval = ScopeApproval(
        id="apr-webrtc",
        target_id="t",
        owner="Equipe",
        purpose="Teste",
        environment=Environment.LAB,
        allowed_hosts=("allowed.test",),
        valid_from=NOW - timedelta(days=3650),
        valid_until=NOW + timedelta(days=3650),
    )
    engine = PolicyEngine(resolver=StaticResolver({}))
    try:
        async with EgressProxy(engine, approval) as proxy, async_playwright() as pw:
            browser = await launch_chromium(pw, proxy, headless=True, sandbox=True)
            try:
                page = await (await browser.new_context()).new_page()
                await page.set_content("<p>webrtc</p>")
                await page.evaluate(OPEN_PEER, port)
                received = None
                for _ in range(30):
                    await asyncio.sleep(0.1)
                    try:
                        received = udp.recvfrom(2048)
                        break
                    except BlockingIOError:
                        continue
            finally:
                await browser.close()
    finally:
        udp.close()
    assert received is None, "o navegador mandou UDP direto, sem passar pela política"
