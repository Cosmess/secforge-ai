"""Servidor HTTP roteirizado para os testes do canal HTTP: grava o que recebe e responde."""

from __future__ import annotations

import asyncio
import contextlib
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta

from secforge.domain import Environment, ScopeApproval
from secforge.scope import PolicyEngine, StaticResolver
from tests.conftest import NOW

API_HOST = "api.secforge.test"
OTHER_HOST = "other.secforge.test"


@dataclass
class Received:
    method: str
    target: str
    headers: dict[str, str]
    body: bytes


Responder = Callable[[Received], bytes]


def http_response(
    status: int = 200,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
    *,
    length: bool = True,
) -> bytes:
    lines = [f"HTTP/1.1 {status} X"]
    for k, v in (headers or {}).items():
        lines.append(f"{k}: {v}")
    if length:
        lines.append(f"Content-Length: {len(body)}")
    lines.append("Connection: close")
    return ("\r\n".join(lines) + "\r\n\r\n").encode() + body


def json_response(payload: str, status: int = 200) -> bytes:
    return http_response(status, payload.encode(), {"Content-Type": "application/json"})


@dataclass
class ScriptServer:
    """Servidor em 127.0.0.1 que chama `responder` para cada requisição recebida."""

    responder: Responder
    delay: float = 0.0
    ssl_context: ssl.SSLContext | None = None
    received: list[Received] = field(default_factory=list)
    _server: asyncio.Server | None = None
    port: int = 0

    async def __aenter__(self) -> ScriptServer:
        self._server = await asyncio.start_server(
            self._handle, "127.0.0.1", 0, ssl=self.ssl_context
        )
        self.port = int(self._server.sockets[0].getsockname()[1])
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._server is not None
        self._server.close()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self._server.wait_closed(), 1)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            request_line, *header_lines = head.decode("latin-1").split("\r\n")
            method, target, _ = request_line.split(" ", 2)
            headers = {}
            for line in header_lines:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            length = int(headers.get("content-length", "0"))
            body = await reader.readexactly(length) if length else b""
            received = Received(method, target, headers, body)
            self.received.append(received)
            if self.delay:
                await asyncio.sleep(self.delay)
            writer.write(self.responder(received))
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


def approval(
    ports: tuple[int, ...],
    *,
    schemes: tuple[str, ...] = ("http",),
    hosts: tuple[str, ...] = (API_HOST, OTHER_HOST),
) -> ScopeApproval:
    return ScopeApproval(
        id="approval-http",
        target_id="target-http",
        owner="Equipe de teste",
        purpose="Teste automatizado do canal HTTP",
        environment=Environment.LAB,
        allowed_schemes=schemes,
        allowed_hosts=hosts,
        allowed_ports=ports,
        allow_private_networks=True,
        valid_from=NOW - timedelta(hours=1),
        valid_until=NOW + timedelta(hours=1),
    )


def engine(table: dict[str, list[str]] | None = None) -> PolicyEngine:
    resolution = table or {API_HOST: ["127.0.0.1"], OTHER_HOST: ["127.0.0.1"]}
    return PolicyEngine(resolver=StaticResolver(resolution), clock=lambda: NOW)
