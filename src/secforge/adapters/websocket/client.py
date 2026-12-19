"""Conexão WebSocket sujeita à política de escopo (ADR-0042).

Mesmo desenho do `PolicyHttpClient` (ADR-0024): a URL passa por `PolicyEngine.check_url` antes
de qualquer byte sair (`ws`→`http`, `wss`→`https`), e a conexão TCP vai **só** para um dos IPs
devolvidos na decisão; o nome original segue no `Host`, no SNI e na verificação do certificado.
O protocolo é o `wsproto` (sans-IO, sobre `h11`); a E/S é nossa, em `asyncio`.

- handshake sem redirect: resposta diferente de 101 é recusa (`handshake_<status>`);
- sem extensões (sem compressão `permessage-deflate`, que ampliaria o tamanho descomprimido);
- limite por mensagem recebida: o que passa de `max_message_bytes` encerra a conexão;
- ping é respondido; quadro binário é descartado (não carrega texto de chat).
"""

from __future__ import annotations

import asyncio
import contextlib
import ssl
from collections import deque
from collections.abc import Collection
from datetime import UTC, datetime
from urllib.parse import urlsplit

from wsproto import ConnectionType, WSConnection
from wsproto.events import (
    AcceptConnection,
    BytesMessage,
    CloseConnection,
    Event,
    Ping,
    RejectConnection,
    Request,
    TextMessage,
)
from wsproto.utilities import LocalProtocolError, RemoteProtocolError

from secforge import __version__
from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.network import EgressEvent, EgressLog
from secforge.domain import ScopeApproval
from secforge.domain.ws_profile import policy_url
from secforge.scope import DEFAULT_PORTS, PolicyEngine

USER_AGENT = f"SecForge-AI/{__version__} (authorized security assessment)"
READ_CHUNK = 64 * 1024


class WsTransportError(Exception):
    """Falha de transporte. `status` é curto e estável, para `Observation.transport_status`."""

    def __init__(self, status: str, detail: str) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status


def _target(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path or "/"
    return f"{path}?{parts.query}" if parts.query else path


def _endpoint(url: str) -> tuple[bool, str, int, str]:
    """(TLS, host, porta, cabeçalho Host) da URL `ws`/`wss`."""
    mapped = urlsplit(policy_url(url))
    scheme = mapped.scheme.lower()
    host = (mapped.hostname or "").lower()
    port = mapped.port or DEFAULT_PORTS.get(scheme, 0)
    shown = f"[{host}]" if ":" in host else host
    header = shown if port == DEFAULT_PORTS.get(scheme) else f"{shown}:{port}"
    return scheme == "https", host, port, header


class PolicyWebSocket:
    """Uma conexão WebSocket aberta. Crie com `connect`; feche com `close`."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        conn: WSConnection,
        max_message_bytes: int,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._conn = conn
        self._max = max_message_bytes
        self._pending: deque[Event] = deque()
        self._partial: list[str] = []
        self._partial_bytes = 0
        self.closed = False

    @classmethod
    async def connect(
        cls,
        url: str,
        engine: PolicyEngine,
        approval: ScopeApproval,
        log: EgressLog,
        *,
        headers: Collection[tuple[str, str]] = (),
        subprotocols: Collection[str] = (),
        ssl_context: ssl.SSLContext | None = None,
        connect_timeout: float = 10.0,
        max_message_bytes: int = 256 * 1024,
    ) -> PolicyWebSocket:
        """Decide, conecta a um IP aprovado e faz o handshake.

        Levanta `ScopeDeniedError` (nada foi enviado) ou `WsTransportError`."""
        decision = engine.check_url(policy_url(url), approval)
        log.add(
            EgressEvent(
                at=datetime.now(UTC),
                method="GET",
                url=url,
                allowed=decision.allowed,
                reason=decision.reason,
            )
        )
        if not decision.allowed:
            raise ScopeDeniedError(url, decision.reason, decision.detail)
        tls, host, port, host_header = _endpoint(url)
        context = (ssl_context or ssl.create_default_context()) if tls else None
        reader, writer = await cls._open(
            decision.resolved_ips, host, port, context, connect_timeout
        )
        conn = WSConnection(ConnectionType.CLIENT)
        socket = cls(reader, writer, conn, max_message_bytes)
        try:
            await socket._write(
                conn.send(
                    Request(
                        host=host_header,
                        target=_target(url),
                        extra_headers=[
                            (k.encode("latin-1"), v.encode("latin-1"))
                            for k, v in (("User-Agent", USER_AGENT), *headers)
                        ],
                        subprotocols=list(subprotocols),
                    )
                )
            )
            await socket._handshake()
        except BaseException:
            await socket.close()
            raise
        return socket

    @staticmethod
    async def _open(
        ips: tuple[str, ...],
        host: str,
        port: int,
        context: ssl.SSLContext | None,
        timeout: float,
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        last: Exception | None = None
        for ip in ips:
            try:
                return await asyncio.wait_for(
                    asyncio.open_connection(
                        ip, port, ssl=context, server_hostname=host if context else None
                    ),
                    timeout,
                )
            except ssl.SSLError as exc:
                raise WsTransportError("tls_error", str(exc)) from exc
            except (OSError, TimeoutError) as exc:
                last = exc
        raise WsTransportError("connect_error", f"nenhum IP aprovado aceitou: {last}")

    async def _write(self, data: bytes) -> None:
        try:
            self._writer.write(data)
            await self._writer.drain()
        except ssl.SSLError as exc:
            raise WsTransportError("tls_error", str(exc)) from exc
        except OSError as exc:
            raise WsTransportError("connection_error", str(exc)) from exc

    async def _fill(self) -> None:
        """Lê da rede até haver ao menos um evento pendente."""
        while not self._pending:
            try:
                data = await self._reader.read(READ_CHUNK)
            except ssl.SSLError as exc:
                raise WsTransportError("tls_error", str(exc)) from exc
            except OSError as exc:
                raise WsTransportError("connection_error", str(exc)) from exc
            try:
                self._conn.receive_data(data or None)
                self._pending.extend(self._conn.events())
            except RemoteProtocolError as exc:
                raise WsTransportError("protocol_error", str(exc)) from exc
            if not data and not self._pending:
                self.closed = True
                raise WsTransportError("connection_closed", "o alvo fechou a conexão")

    async def _handshake(self) -> None:
        await self._fill()
        event = self._pending.popleft()
        if isinstance(event, AcceptConnection):
            return
        if isinstance(event, RejectConnection):
            raise WsTransportError(
                f"handshake_{event.status_code}", "o alvo recusou o upgrade para WebSocket"
            )
        raise WsTransportError("protocol_error", f"evento inesperado no handshake: {event!r}")

    async def send_text(self, text: str) -> None:
        if self.closed:
            raise WsTransportError("connection_closed", "conexão já encerrada")
        try:
            data = self._conn.send(TextMessage(data=text))
        except LocalProtocolError as exc:
            raise WsTransportError("connection_closed", str(exc)) from exc
        await self._write(data)

    async def receive_text(self) -> str:
        """Próxima mensagem de texto completa. Ping é respondido e binário, descartado."""
        while True:
            if self.closed:
                raise WsTransportError("connection_closed", "conexão encerrada")
            await self._fill()
            event = self._pending.popleft()
            if isinstance(event, Ping):
                with contextlib.suppress(LocalProtocolError):
                    await self._write(self._conn.send(event.response()))
                continue
            if isinstance(event, CloseConnection):
                self.closed = True
                with contextlib.suppress(LocalProtocolError, WsTransportError):
                    await self._write(self._conn.send(event.response()))
                raise WsTransportError("connection_closed", f"o alvo fechou ({event.code})")
            if isinstance(event, BytesMessage):
                size = self._partial_bytes + len(event.data)
                self._partial_bytes = 0 if event.message_finished else size
                if size > self._max:
                    await self._too_large()
                continue
            if isinstance(event, TextMessage):
                self._partial_bytes += len(event.data.encode("utf-8"))
                if self._partial_bytes > self._max:
                    await self._too_large()
                self._partial.append(event.data)
                if not event.message_finished:
                    continue
                text = "".join(self._partial)
                self._partial.clear()
                self._partial_bytes = 0
                return text

    async def _too_large(self) -> None:
        await self.close(code=1009)
        raise WsTransportError("message_too_large", f"mensagem maior que {self._max} bytes")

    async def close(self, code: int = 1000) -> None:
        if not self.closed:
            self.closed = True
            with contextlib.suppress(Exception):
                await asyncio.wait_for(self._write(self._conn.send(CloseConnection(code=code))), 2)
        self._writer.close()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self._writer.wait_closed(), 2)
