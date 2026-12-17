"""Cliente HTTP/1.1 sujeito à política de escopo (SPEC §7.3, §14; ADR-0024).

Cada requisição, e cada salto de redirect, passa por `PolicyEngine.check_url` antes de qualquer
byte sair. A conexão TCP vai **só** para um dos IPs devolvidos na decisão; o nome original segue
no `Host`, no SNI e na verificação do certificado. Assim a resolução usada para decidir é a
mesma usada para conectar, o que fecha a janela de DNS rebinding.

Escopo deliberadamente pequeno, sobre `h11` e `asyncio`:

- uma conexão por requisição (`Connection: close`), sem pool, sem cookies, sem proxy do ambiente;
- sem retry: uma requisição com efeito colateral nunca é repetida automaticamente;
- redirect só quando o perfil permite, revalidado a cada salto; ao trocar de origem, os
  cabeçalhos sensíveis (credencial) são descartados;
- limites de tempo total, de tempo de conexão, de cabeçalhos e de tamanho do corpo.
"""

from __future__ import annotations

import asyncio
import contextlib
import ssl
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import h11

from secforge import __version__
from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.network import EgressEvent, EgressLog
from secforge.domain import ScopeApproval
from secforge.scope import DEFAULT_PORTS, PolicyEngine

USER_AGENT = f"SecForge-AI/{__version__} (authorized security assessment)"
MAX_HEADER_BYTES = 64 * 1024
READ_CHUNK = 64 * 1024
_REDIRECTS = frozenset({301, 302, 303, 307, 308})

Sink = Callable[[bytes], bool]
"""Recebe cada trecho do corpo; devolve True para encerrar a leitura (ex.: fim do SSE)."""


class HttpTransportError(Exception):
    """Falha de transporte. `status` é curto e estável, para `Observation.transport_status`."""

    def __init__(self, status: str, detail: str) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status


@dataclass(frozen=True)
class HttpResponse:
    url: str
    status: int
    headers: tuple[tuple[str, str], ...]
    body: bytes
    truncated: bool
    """O corpo passou de `max_bytes`; o que excedeu foi descartado."""
    stopped: bool
    """A leitura foi encerrada pelo `sink` antes do fim do corpo."""
    redirects: int

    def header(self, name: str) -> str | None:
        lowered = name.lower()
        return next((v for k, v in self.headers if k == lowered), None)

    @property
    def is_redirect(self) -> bool:
        return self.status in _REDIRECTS


def _origin(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    return scheme, (parts.hostname or "").lower(), parts.port or DEFAULT_PORTS.get(scheme, 0)


def _target(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path or "/"
    return f"{path}?{parts.query}" if parts.query else path


def _host_header(url: str) -> str:
    scheme, host, port = _origin(url)
    shown = f"[{host}]" if ":" in host else host
    return shown if port == DEFAULT_PORTS.get(scheme) else f"{shown}:{port}"


class PolicyHttpClient:
    """Cliente sem estado. Use uma instância por adaptador; o `log` acumula as decisões."""

    def __init__(
        self,
        engine: PolicyEngine,
        approval: ScopeApproval,
        *,
        ssl_context: ssl.SSLContext | None = None,
        connect_timeout: float = 10.0,
        log: EgressLog | None = None,
    ) -> None:
        self._engine = engine
        self._approval = approval
        self._ssl = ssl_context
        self._connect_timeout = connect_timeout
        self.log = log if log is not None else EgressLog()

    def _ssl_context(self) -> ssl.SSLContext:
        if self._ssl is None:
            self._ssl = ssl.create_default_context()
        return self._ssl

    def _check(self, method: str, url: str) -> tuple[str, ...]:
        decision = self._engine.check_url(url, self._approval)
        self.log.events.append(
            EgressEvent(
                at=datetime.now(UTC),
                method=method,
                url=url,
                allowed=decision.allowed,
                reason=decision.reason,
            )
        )
        if not decision.allowed:
            raise ScopeDeniedError(url, decision.reason, decision.detail)
        return decision.resolved_ips

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: Collection[tuple[str, str]] = (),
        body: bytes | None = None,
        sensitive_headers: Collection[str] = (),
        max_redirects: int = 0,
        max_bytes: int = 1024 * 1024,
        timeout: float = 30.0,
        sink: Sink | None = None,
    ) -> HttpResponse:
        """Envia a requisição e lê a resposta dentro de `timeout` segundos no total.

        Levanta `ScopeDeniedError` (nada foi enviado ao destino negado) ou `HttpTransportError`.
        Redirect além de `max_redirects` volta como resposta 3xx, sem ser seguido.
        """
        sensitive = {h.lower() for h in sensitive_headers}
        current_headers = list(headers)
        current_method, current_body, current_url = method, body, url
        try:
            async with asyncio.timeout(timeout):
                for hop in range(max_redirects + 1):
                    ips = self._check(current_method, current_url)
                    response = await self._send(
                        ips,
                        current_method,
                        current_url,
                        current_headers,
                        current_body,
                        max_bytes,
                        sink,
                        hop,
                    )
                    location = response.header("location")
                    if not response.is_redirect or location is None or hop == max_redirects:
                        return response
                    next_url = urljoin(current_url, location)
                    if _origin(next_url) != _origin(current_url):
                        current_headers = [
                            (k, v) for k, v in current_headers if k.lower() not in sensitive
                        ]
                    if response.status == 303 or (
                        response.status in (301, 302) and current_method == "POST"
                    ):
                        current_method, current_body = "GET", None
                    current_url = next_url
        except TimeoutError as exc:
            raise HttpTransportError("timeout", f"sem resposta completa em {timeout:g}s") from exc
        raise AssertionError("inalcançável")  # pragma: no cover

    async def _connect(
        self, ips: tuple[str, ...], url: str
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        scheme, host, port = _origin(url)
        tls = self._ssl_context() if scheme == "https" else None
        last: Exception | None = None
        for ip in ips:
            try:
                return await asyncio.wait_for(
                    asyncio.open_connection(
                        ip, port, ssl=tls, server_hostname=host if tls else None
                    ),
                    self._connect_timeout,
                )
            except ssl.SSLError as exc:
                raise HttpTransportError("tls_error", str(exc)) from exc
            except (OSError, TimeoutError) as exc:
                last = exc
        raise HttpTransportError("connect_error", f"nenhum IP aprovado aceitou: {last}")

    async def _send(
        self,
        ips: tuple[str, ...],
        method: str,
        url: str,
        headers: list[tuple[str, str]],
        body: bytes | None,
        max_bytes: int,
        sink: Sink | None,
        hop: int,
    ) -> HttpResponse:
        reader, writer = await self._connect(ips, url)
        conn = h11.Connection(our_role=h11.CLIENT, max_incomplete_event_size=MAX_HEADER_BYTES)
        request_headers = [
            ("Host", _host_header(url)),
            ("User-Agent", USER_AGENT),
            ("Connection", "close"),
            ("Accept-Encoding", "identity"),
            *headers,
        ]
        if body is not None:
            request_headers.append(("Content-Length", str(len(body))))
        try:
            writer.write(
                conn.send(h11.Request(method=method, target=_target(url), headers=request_headers))
            )
            if body:
                writer.write(conn.send(h11.Data(data=body)))
            writer.write(conn.send(h11.EndOfMessage()))
            await writer.drain()
            return await self._read(conn, reader, url, max_bytes, sink, hop)
        except h11.ProtocolError as exc:
            raise HttpTransportError("protocol_error", str(exc)) from exc
        except ssl.SSLError as exc:
            raise HttpTransportError("tls_error", str(exc)) from exc
        except OSError as exc:
            raise HttpTransportError("connection_error", str(exc)) from exc
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    @staticmethod
    async def _read(
        conn: h11.Connection,
        reader: asyncio.StreamReader,
        url: str,
        max_bytes: int,
        sink: Sink | None,
        hop: int,
    ) -> HttpResponse:
        status = 0
        response_headers: tuple[tuple[str, str], ...] = ()
        body = bytearray()
        truncated = stopped = False
        while True:
            event = conn.next_event()
            if event is h11.NEED_DATA:
                data = await reader.read(READ_CHUNK)
                conn.receive_data(data)  # b"" sinaliza fim da conexão
                continue
            if isinstance(event, h11.InformationalResponse):
                continue
            if isinstance(event, h11.Response):
                status = event.status_code
                response_headers = tuple(
                    (k.decode("latin-1").lower(), v.decode("latin-1")) for k, v in event.headers
                )
                continue
            if isinstance(event, h11.Data):
                room = max_bytes - len(body)
                chunk = bytes(event.data[:room])
                body.extend(chunk)
                if len(event.data) > room:
                    truncated = True
                if sink is not None and chunk and sink(chunk):
                    stopped = True
                if truncated or stopped:
                    break
                continue
            if isinstance(event, (h11.EndOfMessage, h11.ConnectionClosed)):
                break
        if status == 0:
            raise HttpTransportError("protocol_error", "conexão encerrada sem resposta")
        return HttpResponse(
            url=url,
            status=status,
            headers=response_headers,
            body=bytes(body),
            truncated=truncated,
            stopped=stopped,
            redirects=hop,
        )
