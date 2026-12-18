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

Por padrão o proxy escuta apenas em 127.0.0.1 e vive enquanto durar a sessão do navegador. No
modo endurecido (ADR-0033) o Chromium roda em outro contêiner: o proxy escuta no endereço da
aplicação na rede interna do browser e exige uma credencial aleatória por sessão
(`Proxy-Authorization: Basic`), que só o contexto criado pelo SecForge conhece.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hmac
import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import urlsplit

from secforge.adapters.network import EgressEvent, EgressLog
from secforge.domain import ScopeApproval
from secforge.scope import DenyReason, PolicyEngine

MAX_HEAD_BYTES = 64 * 1024
HEAD_TIMEOUT_SECONDS = 15.0
CONNECT_TIMEOUT_SECONDS = 10.0
_HOP_BY_HOP = {b"proxy-connection", b"proxy-authorization", b"connection", b"keep-alive"}
MAX_REQUEST_BODY_BYTES = 8 * 1024 * 1024
BODY_TIMEOUT_SECONDS = 30.0
RESPONSE_IDLE_SECONDS = 60.0
CREDENTIAL_BYTES = 24


def random_credentials() -> tuple[str, str]:
    """Usuário e senha descartáveis para uma sessão do proxy."""
    return f"sf-{secrets.token_hex(6)}", secrets.token_urlsafe(CREDENTIAL_BYTES)


class EgressProxy:
    """Proxy HTTP de saída com decisão de escopo por conexão."""

    def __init__(
        self,
        engine: PolicyEngine,
        approval: ScopeApproval,
        *,
        host: str = "127.0.0.1",
        credentials: tuple[str, str] | None = None,
        current: Callable[[], ScopeApproval] | None = None,
    ) -> None:
        """`current`, se dado, relê a autorização a cada conexão nova: uma revogação vale
        na hora, mesmo numa sessão longa (login manual, ADR-0035)."""
        self._engine = engine
        self._fixed_approval = approval
        self._current = current
        self._host = host
        self.credentials = credentials
        self._expected_auth = (
            b"basic " + base64.b64encode(f"{credentials[0]}:{credentials[1]}".encode())
            if credentials is not None
            else None
        )
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self.log = EgressLog()
        self.rejected_auth = 0
        """Conexões recusadas por falta de credencial (modo endurecido)."""

    @property
    def address(self) -> tuple[str, int]:
        if self._server is None:
            raise RuntimeError("proxy não iniciado")
        host, port = self._server.sockets[0].getsockname()[:2]
        return str(host), int(port)

    @property
    def url(self) -> str:
        host, port = self.address
        return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._on_client, host=self._host, port=0)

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

    @property
    def _approval(self) -> ScopeApproval:
        return self._current() if self._current is not None else self._fixed_approval

    def _record(self, method: str, url: str, allowed: bool, reason: DenyReason | None) -> None:
        self.log.add(EgressEvent(datetime.now(UTC), method, url, allowed, reason))

    def _authorized(self, header_block: bytes) -> bool:
        if self._expected_auth is None:
            return True
        for line in header_block.split(b"\r\n"):
            name, _, value = line.partition(b":")
            if name.strip().lower() == b"proxy-authorization":
                scheme, _, token = value.strip().partition(b" ")
                given = scheme.lower() + b" " + token.strip()
                return hmac.compare_digest(given, self._expected_auth)
        return False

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
        if not self._authorized(rest):
            self.rejected_auth += 1
            await _reply(
                writer,
                407,
                "Proxy Authentication Required",
                b'Proxy-Authenticate: Basic realm="secforge"\r\n',
            )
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
        # A decisão resolve nomes (bloqueante) e pode reler a autorização no banco: fica fora
        # do laço de eventos, para um nome lento não travar as outras conexões.
        approval = await asyncio.to_thread(lambda: self._approval)
        for scheme in approval.allowed_schemes:
            url = f"{scheme}://{host}:{parts.port}/"
            decision = await asyncio.to_thread(self._engine.check_url, url, approval)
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
        approval = await asyncio.to_thread(lambda: self._approval)
        decision = await asyncio.to_thread(self._engine.check_url, target, approval)
        self._record(method, target, decision.allowed, decision.reason)
        if not decision.allowed:
            await _reply(writer, 403, "Forbidden by SecForge scope policy")
            return

        parts = urlsplit(target)
        if parts.scheme.lower() != "http":  # https só por CONNECT, nunca em claro na porta 80
            await _reply(writer, 400, "Bad Request")
            return
        length = _content_length(header_block)
        if length is None:  # corpo chunked ou tamanho inválido: sem enquadramento seguro
            await _reply(writer, 411, "Length Required")
            return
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
        try:
            new_head = b" ".join((method.encode(), path.encode(), version)) + b"\r\n"
            up_writer.write(new_head + b"\r\n".join(headers) + b"\r\n\r\n")
            # Exatamente um pedido por conexão (ADR-0012): só o corpo declarado segue; o que o
            # cliente mandar depois nunca chega ao destino sem passar pela política.
            if length:
                body = await asyncio.wait_for(
                    reader.readexactly(length), timeout=BODY_TIMEOUT_SECONDS
                )
                up_writer.write(body)
            await up_writer.drain()
            response_head = await asyncio.wait_for(
                up_reader.readuntil(b"\r\n\r\n"), timeout=BODY_TIMEOUT_SECONDS
            )
            writer.write(_close_response(response_head))
            await writer.drain()
            await _pipe(up_reader, writer, idle=RESPONSE_IDLE_SECONDS)
        finally:
            up_writer.close()
            with contextlib.suppress(Exception):
                await up_writer.wait_closed()


def _content_length(header_block: bytes) -> int | None:
    """Tamanho do corpo do pedido; `None` se for chunked, inválido ou grande demais."""
    length = 0
    for line in header_block.split(b"\r\n"):
        name, _, value = line.partition(b":")
        key = name.strip().lower()
        if key == b"transfer-encoding":
            return None
        if key == b"content-length":
            raw = value.strip()
            if not raw.isdigit():
                return None
            length = int(raw)
    return length if length <= MAX_REQUEST_BODY_BYTES else None


def _close_response(head: bytes) -> bytes:
    """Cabeçalho da resposta sem os de conexão e com `Connection: close`: o navegador não
    reaproveita a conexão do proxy para outro pedido."""
    status, _, rest = head.rstrip(b"\r\n").partition(b"\r\n")
    kept = [
        line
        for line in rest.split(b"\r\n")
        if line and line.split(b":", 1)[0].strip().lower() not in _HOP_BY_HOP
    ]
    return b"\r\n".join((status, *kept, b"Connection: close")) + b"\r\n\r\n"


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


async def _pipe(
    src: asyncio.StreamReader, dst: asyncio.StreamWriter, idle: float | None = None
) -> None:
    try:
        while chunk := await asyncio.wait_for(src.read(64 * 1024), timeout=idle):
            dst.write(chunk)
            await dst.drain()
    except (ConnectionError, TimeoutError, asyncio.CancelledError):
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


async def _reply(
    writer: asyncio.StreamWriter, status: int, reason: str, extra_headers: bytes = b""
) -> None:
    body = f"{status} {reason}\n".encode()
    writer.write(
        f"HTTP/1.1 {status} {reason}\r\nContent-Type: text/plain\r\n".encode()
        + extra_headers
        + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
        + body
    )
    with contextlib.suppress(ConnectionError):
        await writer.drain()
