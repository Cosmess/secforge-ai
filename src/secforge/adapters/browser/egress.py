"""Egress proxy que aplica o policy engine a cada conexão do navegador (ADR-0012).

O Chromium é configurado para mandar **todo** o tráfego para este proxy, inclusive loopback,
saltos de redirect e WebSockets. Para cada requisição o proxy chama `PolicyEngine.check_url`
e, se permitida, conecta **somente** aos IPs devolvidos na decisão, o que fecha a janela de
DNS rebinding entre a checagem e a conexão.

Escopo deliberadamente pequeno:

- HTTP simples: a requisição em forma absoluta é reescrita para forma de origem, com
  `Connection: close`, e os bytes são repassados até o fim da resposta.
- HTTPS e WebSocket: túnel `CONNECT` para host e porta aprovados; o TLS é ponta a ponta e o
  proxy não inspeciona o conteúdo.

O proxy escuta apenas em 127.0.0.1 e vive enquanto durar a sessão do navegador. No modo
endurecido (M7) a mesma lógica roda fora do processo do navegador.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlsplit

from secforge.domain import ScopeApproval
from secforge.scope import DenyReason, PolicyEngine

MAX_HEAD_BYTES = 64 * 1024
HEAD_TIMEOUT_SECONDS = 15.0
CONNECT_TIMEOUT_SECONDS = 10.0
_HOP_BY_HOP = {b"proxy-connection", b"proxy-authorization", b"connection", b"keep-alive"}


@dataclass(frozen=True)
class EgressEvent:
    """Registro de auditoria de uma tentativa de conexão."""

    at: datetime
    method: str
    url: str
    allowed: bool
    reason: DenyReason | None = None


@dataclass
class EgressLog:
    events: list[EgressEvent] = field(default_factory=list)

    @property
    def blocked(self) -> list[EgressEvent]:
        return [e for e in self.events if not e.allowed]

    @property
    def allowed(self) -> list[EgressEvent]:
        return [e for e in self.events if e.allowed]


class EgressProxy:
    """Proxy HTTP de saída com decisão de escopo por conexão."""

    def __init__(self, engine: PolicyEngine, approval: ScopeApproval) -> None:
        self._engine = engine
        self._approval = approval
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self.log = EgressLog()

    @property
    def address(self) -> tuple[str, int]:
        if self._server is None:
            raise RuntimeError("proxy não iniciado")
        host, port = self._server.sockets[0].getsockname()[:2]
        return str(host), int(port)

    @property
    def url(self) -> str:
        host, port = self.address
        return f"http://{host}:{port}"

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._on_client, host="127.0.0.1", port=0)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def __aenter__(self) -> EgressProxy:
        await self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.stop()

    # ------------------------------------------------------------------------------------------

    def _record(self, method: str, url: str, allowed: bool, reason: DenyReason | None) -> None:
        self.log.events.append(EgressEvent(datetime.now(UTC), method, url, allowed, reason))

    async def _on_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._tasks.add(task)
        try:
            await self._handle(reader, writer)
        except (
            ConnectionError,
            TimeoutError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ):
            pass
        finally:
            if task is not None:
                self._tasks.discard(task)
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=HEAD_TIMEOUT_SECONDS)
        if len(head) > MAX_HEAD_BYTES:
            await _reply(writer, 431, "Request Header Fields Too Large")
            return
        request_line, _, rest = head.partition(b"\r\n")
        try:
            method_b, target_b, version_b = request_line.split(b" ", 2)
            method, target = method_b.decode("ascii"), target_b.decode("ascii")
        except (ValueError, UnicodeDecodeError):
            await _reply(writer, 400, "Bad Request")
            return

        if method == "CONNECT":
            await self._handle_connect(target, reader, writer)
        else:
            await self._handle_http(method, target, version_b, rest, reader, writer)

    async def _handle_connect(
        self, target: str, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        parts = urlsplit(f"//{target}")
        if parts.hostname is None or parts.port is None:
            await _reply(writer, 400, "Bad Request")
            return
        host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        # Um túnel não revela o esquema; vale o primeiro esquema autorizado que aceite a porta.
        decision = None
        url = ""
        for scheme in self._approval.allowed_schemes:
            url = f"{scheme}://{host}:{parts.port}/"
            decision = self._engine.check_url(url, self._approval)
            if decision.allowed:
                break
        if decision is None:  # inalcançável: allowed_schemes nunca é vazio
            await _reply(writer, 400, "Bad Request")
            return
        self._record("CONNECT", url, decision.allowed, decision.reason)
        if not decision.allowed:
            await _reply(writer, 403, "Forbidden by SecForge scope policy")
            return

        upstream = await _open_pinned(decision.resolved_ips, parts.port)
        if upstream is None:
            await _reply(writer, 502, "Bad Gateway")
            return
        up_reader, up_writer = upstream
        writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await writer.drain()
        await _relay(reader, writer, up_reader, up_writer)

    async def _handle_http(
        self,
        method: str,
        target: str,
        version: bytes,
        header_block: bytes,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        decision = self._engine.check_url(target, self._approval)
        self._record(method, target, decision.allowed, decision.reason)
        if not decision.allowed:
            await _reply(writer, 403, "Forbidden by SecForge scope policy")
            return

        parts = urlsplit(target)
        port = parts.port or 80
        path = parts.path or "/"
        if parts.query:
            path = f"{path}?{parts.query}"
        headers = [
            line
            for line in header_block.split(b"\r\n")
            if line and line.split(b":", 1)[0].strip().lower() not in _HOP_BY_HOP
        ]
        headers.append(b"Connection: close")
        upstream = await _open_pinned(decision.resolved_ips, port)
        if upstream is None:
            await _reply(writer, 502, "Bad Gateway")
            return
        up_reader, up_writer = upstream
        new_head = b" ".join((method.encode(), path.encode(), version)) + b"\r\n"
        up_writer.write(new_head + b"\r\n".join(headers) + b"\r\n\r\n")
        await up_writer.drain()
        await _relay(reader, writer, up_reader, up_writer)


async def _open_pinned(
    ips: tuple[str, ...], port: int
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter] | None:
    """Conecta ao primeiro IP aprovado que responder. Nunca resolve nomes novamente."""
    for ip in ips:
        try:
            return await asyncio.wait_for(
                asyncio.open_connection(ip, port), timeout=CONNECT_TIMEOUT_SECONDS
            )
        except (OSError, TimeoutError):
            continue
    return None


async def _pipe(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
    try:
        while chunk := await src.read(64 * 1024):
            dst.write(chunk)
            await dst.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        with contextlib.suppress(Exception):
            if dst.can_write_eof():
                dst.write_eof()


async def _relay(
    client_reader: asyncio.StreamReader,
    client_writer: asyncio.StreamWriter,
    up_reader: asyncio.StreamReader,
    up_writer: asyncio.StreamWriter,
) -> None:
    try:
        await asyncio.gather(_pipe(client_reader, up_writer), _pipe(up_reader, client_writer))
    finally:
        up_writer.close()
        with contextlib.suppress(Exception):
            await up_writer.wait_closed()


async def _reply(writer: asyncio.StreamWriter, status: int, reason: str) -> None:
    body = f"{status} {reason}\n".encode()
    writer.write(
        f"HTTP/1.1 {status} {reason}\r\nContent-Type: text/plain\r\n"
        f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
        + body
    )
    with contextlib.suppress(ConnectionError):
        await writer.drain()
