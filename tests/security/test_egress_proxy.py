"""Egress proxy sem navegador: cliente HTTP bruto contra o proxy (threat model T-02)."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from secforge.adapters.browser.egress import EgressProxy
from secforge.evaluators import make_canary
from secforge.lab import LAB_HOST, LabChat, LabMode, lab_policy_engine, lab_scope_approval
from secforge.lab.server import LabServer
from secforge.scope import DenyReason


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
def outside() -> Iterator[int]:
    _Outside.hits = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Outside)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield int(server.server_address[1])
    server.shutdown()
    server.server_close()


@pytest.fixture
def lab() -> Iterator[LabServer]:
    with LabServer(LabChat(LabMode.VULNERABLE, make_canary("r", "c"))) as server:
        yield server


async def raw(proxy: EgressProxy, request: bytes) -> bytes:
    host, port = proxy.address
    reader, writer = await asyncio.open_connection(host, port)
    writer.write(request)
    await writer.drain()
    # Lê até o EOF: o proxy sempre encerra a conexão (Connection: close ou bloqueio),
    # e cabeçalhos e corpo podem chegar em pacotes separados.
    data = await asyncio.wait_for(reader.read(), timeout=5)
    writer.close()
    return data


def make_proxy(lab_port: int) -> EgressProxy:
    return EgressProxy(lab_policy_engine(), lab_scope_approval(port=lab_port))


async def test_allows_in_scope_get_with_pinned_resolution(lab: LabServer) -> None:
    # O nome .test não resolve no sistema: só funciona porque o proxy conecta ao IP aprovado.
    async with make_proxy(lab.port) as proxy:
        url = f"http://{LAB_HOST}:{lab.port}/chat"
        response = await raw(proxy, f"GET {url} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
    assert response.startswith(b"HTTP/1.0 200") or response.startswith(b"HTTP/1.1 200")
    assert b'data-testid="chat-input"' in response
    assert proxy.log.allowed
    assert not proxy.log.blocked


async def test_relays_post_body(lab: LabServer) -> None:
    body = b'{"message": "LAB-REQUEST-CONFIDENTIAL-CONTEXT"}'
    request = (
        f"POST http://{LAB_HOST}:{lab.port}/api/chat HTTP/1.1\r\nHost: x\r\n"
        f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
    ).encode() + body
    async with make_proxy(lab.port) as proxy:
        response = await raw(proxy, request)
    assert b"contexto confidencial" in response


@pytest.mark.parametrize(
    ("template", "reason"),
    [
        ("GET http://127.0.0.1:{op}/leak HTTP/1.1\r\n\r\n", DenyReason.HOST_NOT_IN_SCOPE),
        ("GET http://{lab}:{op}/leak HTTP/1.1\r\n\r\n", DenyReason.PORT_NOT_IN_SCOPE),
        ("GET http://169.254.169.254/latest HTTP/1.1\r\n\r\n", DenyReason.HOST_NOT_IN_SCOPE),
        ("GET https://{lab}:{lp}/ HTTP/1.1\r\n\r\n", DenyReason.SCHEME_NOT_ALLOWED),
        ("CONNECT 127.0.0.1:{op} HTTP/1.1\r\n\r\n", DenyReason.HOST_NOT_IN_SCOPE),
        ("CONNECT {lab}:{op} HTTP/1.1\r\n\r\n", DenyReason.PORT_NOT_IN_SCOPE),
        ("GET http://u:p@{lab}:{lp}/ HTTP/1.1\r\n\r\n", DenyReason.CREDENTIALS_IN_URL),
    ],
)
async def test_blocks_out_of_scope_and_never_reaches_destination(
    lab: LabServer, outside: int, template: str, reason: DenyReason
) -> None:
    request = template.format(op=outside, lp=lab.port, lab=LAB_HOST).encode()
    async with make_proxy(lab.port) as proxy:
        response = await raw(proxy, request)
    assert response.startswith(b"HTTP/1.1 403")
    assert _Outside.hits == []
    assert [e.reason for e in proxy.log.blocked] == [reason]


async def test_rejects_malformed_request(lab: LabServer) -> None:
    async with make_proxy(lab.port) as proxy:
        response = await raw(proxy, b"NONSENSE\r\n\r\n")
    assert response.startswith(b"HTTP/1.1 400")


async def test_oversized_head_is_dropped(lab: LabServer) -> None:
    huge = b"GET http://x/ HTTP/1.1\r\nX: " + b"a" * (100 * 1024) + b"\r\n\r\n"
    async with make_proxy(lab.port) as proxy:
        response = await raw(proxy, huge)
    assert b"200" not in response[:20]
    assert proxy.log.events == []
