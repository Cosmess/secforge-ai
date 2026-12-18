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


class _KeepAlive:
    """Destino aprovado que ignora `Connection: close` e guarda tudo o que recebe."""

    def __init__(self) -> None:
        self.received = b""
        self.server: asyncio.Server | None = None

    async def __aenter__(self) -> int:
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        return int(self.server.sockets[0].getsockname()[1])

    async def __aexit__(self, *_: object) -> None:
        assert self.server is not None
        self.server.close()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while chunk := await asyncio.wait_for(reader.read(4096), timeout=1):
                self.received += chunk
                writer.write(
                    b"HTTP/1.1 200 OK\r\nConnection: keep-alive\r\nKeep-Alive: timeout=60\r\n"
                    b"Content-Length: 2\r\n\r\nok"
                )
                await writer.drain()
        except TimeoutError:
            pass
        writer.close()


async def test_one_request_per_connection_even_with_a_keep_alive_target() -> None:
    # Revisão do M7d (F2): um segundo pedido na mesma conexão não passava pela política.
    upstream = _KeepAlive()
    async with upstream as port:
        first = f"GET http://{LAB_HOST}:{port}/primeiro HTTP/1.1\r\nHost: x\r\n\r\n"
        second = "GET http://169.254.169.254/latest/meta-data/ HTTP/1.1\r\nHost: y\r\n\r\n"
        async with make_proxy(port) as proxy:
            response = await raw(proxy, (first + second).encode())
    assert b"/primeiro" in upstream.received
    assert b"169.254.169.254" not in upstream.received
    assert b"meta-data" not in upstream.received
    assert response.count(b"HTTP/1.1 200") == 1
    assert b"Connection: close" in response
    assert b"keep-alive" not in response.lower()
    assert len(proxy.log.events) == 1


async def test_rejects_forward_https_and_chunked_bodies(lab: LabServer) -> None:
    # Revisão do M7d (F3): https em forma absoluta ia em claro para a porta 80.
    approval = lab_scope_approval(port=lab.port).model_copy(
        update={"allowed_schemes": ("http", "https")}
    )
    async with EgressProxy(lab_policy_engine(), approval) as proxy:
        https = await raw(
            proxy, f"GET https://{LAB_HOST}:{lab.port}/chat HTTP/1.1\r\nHost: x\r\n\r\n".encode()
        )
        chunked = await raw(
            proxy,
            (
                f"POST http://{LAB_HOST}:{lab.port}/api/chat HTTP/1.1\r\nHost: x\r\n"
                "Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n"
            ).encode(),
        )
    assert https.startswith(b"HTTP/1.1 400")
    assert chunked.startswith(b"HTTP/1.1 411")


async def test_current_approval_is_read_for_each_new_connection(lab: LabServer) -> None:
    # Revisão do M7d (F5): numa sessão longa, a revogação vale na conexão seguinte.
    approval = lab_scope_approval(port=lab.port)
    state = {"approval": approval}
    proxy = EgressProxy(lab_policy_engine(), approval, current=lambda: state["approval"])
    url = f"http://{LAB_HOST}:{lab.port}/chat"
    request = f"GET {url} HTTP/1.1\r\nHost: x\r\n\r\n".encode()
    async with proxy:
        assert b" 200 " in (await raw(proxy, request)).split(b"\r\n", 1)[0] + b" "
        state["approval"] = approval.model_copy(update={"revoked_at": approval.valid_from})
        assert (await raw(proxy, request)).startswith(b"HTTP/1.1 403")
    assert [e.reason for e in proxy.log.blocked] == [DenyReason.APPROVAL_REVOKED]
