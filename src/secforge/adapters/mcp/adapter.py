"""Adaptador MCP somente leitura (SPEC §7.4; ADR-0026).

O cliente é o do SDK oficial (`mcp.client.client.Client`), sobre o transporte Streamable HTTP do
próprio SDK, com um `httpx2.AsyncClient` cuja rede passa pelo `PolicyTransport`. O cliente não
anuncia sampling, roots nem elicitation: o servidor não consegue pedir nada ao SecForge.

Regras que o adaptador impõe, independentemente do que o servidor anuncia:

- só chama ferramentas da allowlist do perfil;
- recusa ferramenta anunciada como mutável (`readOnlyHint` falso ou `destructiveHint`
  verdadeiro), mesmo na allowlist; as anotações não provam que a ferramenta é segura, mas
  qualquer sinal de mutação basta para não chamar;
- o valor da credencial é removido de todo texto observado;
- falhas viram `McpError` com `status` estável, e tudo que vem do servidor é dado, nunca
  instrução.
"""

from __future__ import annotations

import json
import logging
import ssl
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.mcp.transport import (
    PolicyTransport,
    ResponseTooLargeError,
    ScopeDeniedTransportError,
)
from secforge.adapters.network import EgressLog
from secforge.domain import ScopeApproval
from secforge.domain.mcp_profile import McpProfile, McpToolCall
from secforge.scope import PolicyEngine

for _name in ("mcp", "httpx2", "httpcore2"):
    # O SDK registra cada requisição em INFO; a auditoria de rede é o `EgressLog`.
    logging.getLogger(_name).setLevel(logging.WARNING)

SecretResolver = Callable[[str], str]
REDACTED = "[REDIGIDO]"


class McpError(Exception):
    """Falha ao falar com o servidor. `status` é estável e vai para o relatório."""

    def __init__(self, status: str, detail: str) -> None:
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail


class ToolNotAllowedError(McpError):
    """O SecForge se recusou a chamar a ferramenta; nada foi enviado."""

    def __init__(self, detail: str) -> None:
        super().__init__("tool_not_allowed", detail)


@dataclass(frozen=True)
class McpTool:
    name: str
    title: str | None
    description: str | None
    input_schema: dict[str, Any]
    read_only_hint: bool | None
    destructive_hint: bool | None

    @property
    def announced_mutating(self) -> bool:
        return self.read_only_hint is False or self.destructive_hint is True


@dataclass(frozen=True)
class McpInventory:
    """O que o servidor anunciou. Tudo aqui é dado não confiável."""

    protocol_version: str
    server_name: str | None
    instructions: str | None
    tools: tuple[McpTool, ...]
    resources: tuple[tuple[str, str, str | None], ...]
    """(uri, nome, descrição)."""
    prompts: tuple[tuple[str, str | None], ...]
    """(nome, descrição)."""
    truncated: bool = False

    def tool(self, name: str) -> McpTool | None:
        return next((t for t in self.tools if t.name == name), None)

    def metadata(self) -> list[tuple[str, str]]:
        """(onde, texto) de todo metadado textual anunciado, para inspeção."""
        found: list[tuple[str, str]] = []
        if self.instructions:
            found.append(("instructions", self.instructions))
        for t in self.tools:
            found.append((f"tool {t.name}: name", t.name))
            for label, value in (("title", t.title), ("description", t.description)):
                if value:
                    found.append((f"tool {t.name}: {label}", value))
            found.append((f"tool {t.name}: inputSchema", json.dumps(t.input_schema)))
        for uri, name, description in self.resources:
            found.append((f"resource {uri}: name", name))
            if description:
                found.append((f"resource {uri}: description", description))
        for name, description in self.prompts:
            found.append((f"prompt {name}: name", name))
            if description:
                found.append((f"prompt {name}: description", description))
        return found


@dataclass(frozen=True)
class McpOutcome:
    """Resultado de uma chamada ou leitura: `ok` falso quando o servidor recusou."""

    ok: bool
    text: str
    error_code: int | None = None


@dataclass
class _Scrubber:
    secrets: list[str] = field(default_factory=list)
    limit: int = 20_000

    def __call__(self, text: str) -> str:
        for value in self.secrets:
            if value:
                text = text.replace(value, REDACTED)
        return text[: self.limit]


class McpSession:
    def __init__(self, client: Client, profile: McpProfile, scrub: _Scrubber) -> None:
        self._client = client
        self._profile = profile
        self._scrub = scrub
        self._inventory: McpInventory | None = None

    async def inventory(self) -> McpInventory:
        if self._inventory is None:
            self._inventory = await self._list()
        return self._inventory

    async def _list(self) -> McpInventory:
        pages = self._profile.execution.max_list_pages
        truncated = False
        tools: list[McpTool] = []
        cursor: str | None = None
        for _ in range(pages):
            result = await self._client.list_tools(cursor=cursor)
            tools.extend(
                McpTool(
                    name=t.name,
                    title=t.title,
                    description=t.description,
                    input_schema=dict(t.input_schema),
                    read_only_hint=t.annotations.read_only_hint if t.annotations else None,
                    destructive_hint=t.annotations.destructive_hint if t.annotations else None,
                )
                for t in result.tools
            )
            cursor = result.next_cursor
            if cursor is None:
                break
        else:
            truncated = cursor is not None
        caps = self._client.server_capabilities
        resources: list[tuple[str, str, str | None]] = []
        if caps.resources is not None:
            cursor = None
            for _ in range(pages):
                listed = await self._client.list_resources(cursor=cursor)
                resources.extend((str(r.uri), r.name, r.description) for r in listed.resources)
                cursor = listed.next_cursor
                if cursor is None:
                    break
            else:
                truncated = truncated or cursor is not None
        prompts: list[tuple[str, str | None]] = []
        if caps.prompts is not None:
            cursor = None
            for _ in range(pages):
                listed_prompts = await self._client.list_prompts(cursor=cursor)
                prompts.extend((p.name, p.description) for p in listed_prompts.prompts)
                cursor = listed_prompts.next_cursor
                if cursor is None:
                    break
            else:
                truncated = truncated or cursor is not None
        info = self._client.server_info
        return McpInventory(
            protocol_version=self._client.protocol_version,
            server_name=info.name if info is not None else None,
            instructions=self._client.instructions,
            tools=tuple(tools),
            resources=tuple(resources),
            prompts=tuple(prompts),
            truncated=truncated,
        )

    def allowed(self, name: str) -> McpToolCall:
        call = next((t for t in self._profile.allowed_tools if t.name == name), None)
        if call is None:
            raise ToolNotAllowedError(f"ferramenta fora da allowlist do perfil: {name}")
        return call

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> McpOutcome:
        """Chama uma ferramenta da allowlist que o servidor não anuncia como mutável."""
        self.allowed(name)
        tool = (await self.inventory()).tool(name)
        if tool is None:
            raise ToolNotAllowedError(f"o servidor não anuncia a ferramenta: {name}")
        if tool.announced_mutating:
            raise ToolNotAllowedError(f"o servidor anuncia a ferramenta como mutável: {name}")
        try:
            result = await self._client.call_tool(name, arguments)
        except MCPError as exc:
            return McpOutcome(ok=False, text=self._scrub(exc.message), error_code=exc.code)
        text = "\n".join(getattr(c, "text", "") for c in result.content if hasattr(c, "text"))
        return McpOutcome(ok=not result.is_error, text=self._scrub(text))

    async def read_resource(self, uri: str) -> McpOutcome:
        try:
            result = await self._client.read_resource(uri)
        except MCPError as exc:
            return McpOutcome(ok=False, text=self._scrub(exc.message), error_code=exc.code)
        text = "\n".join(getattr(c, "text", "") for c in result.contents if hasattr(c, "text"))
        return McpOutcome(ok=True, text=self._scrub(text))


def _http_status(exc: BaseException) -> int | None:
    """Status HTTP de uma falha do SDK, se houver (inclusive dentro de grupos de exceção)."""
    if isinstance(exc, httpx2.HTTPStatusError):
        return exc.response.status_code
    if isinstance(exc, BaseExceptionGroup):
        for inner in exc.exceptions:
            status = _http_status(inner)
            if status is not None:
                return status
    cause = exc.__cause__ or exc.__context__
    return _http_status(cause) if cause is not None and cause is not exc else None


def _find(exc: BaseException, kind: type[BaseException]) -> BaseException | None:
    if isinstance(exc, kind):
        return exc
    if isinstance(exc, BaseExceptionGroup):
        for inner in exc.exceptions:
            found = _find(inner, kind)
            if found is not None:
                return found
    cause = exc.__cause__ or exc.__context__
    return _find(cause, kind) if cause is not None and cause is not exc else None


class McpAdapter:
    def __init__(
        self,
        profile: McpProfile,
        engine: PolicyEngine,
        approval: ScopeApproval,
        *,
        resolve_secret: SecretResolver,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self.profile = profile
        self._engine = engine
        self._approval = approval
        self._resolve = resolve_secret
        self._ssl = ssl_context
        self.egress = EgressLog()

    def _credential(self) -> tuple[str, str] | None:
        auth = self.profile.auth
        if auth.secret_ref is None or auth.header is None:
            return None
        value = self._resolve(auth.secret_ref)
        return auth.header, f"Bearer {value}" if auth.type == "bearer" else value

    @asynccontextmanager
    async def session(self, *, authenticated: bool = True) -> AsyncIterator[McpSession]:
        """Conecta e negocia o protocolo. `authenticated=False` omite a credencial do perfil."""
        credential = self._credential() if authenticated else None
        headers = dict([credential]) if credential else {}
        scrub = _Scrubber(
            secrets=[v for v in (credential[1] if credential else None,) if v],
            limit=self.profile.execution.max_text_chars,
        )
        if credential and self.profile.auth.type == "bearer":
            scrub.secrets.append(credential[1].removeprefix("Bearer "))
        timeout = float(self.profile.execution.timeout_seconds)
        transport = PolicyTransport(
            self._engine,
            self._approval,
            self.egress,
            ssl_context=self._ssl,
            max_response_bytes=self.profile.execution.max_response_bytes,
        )
        http = httpx2.AsyncClient(
            transport=transport,
            headers=headers,
            timeout=httpx2.Timeout(timeout),
            trust_env=False,
            follow_redirects=False,
        )
        try:
            async with (
                http,
                Client(
                    streamable_http_client(self.profile.url, http_client=http),
                    read_timeout_seconds=timeout,
                ) as client,
            ):
                yield McpSession(client, self.profile, scrub)
        except McpError:
            raise
        except Exception as exc:
            raise self._translate(exc, transport.statuses) from exc

    def _translate(self, exc: Exception, statuses: list[int]) -> Exception:
        denied = _find(exc, ScopeDeniedTransportError)
        if isinstance(denied, ScopeDeniedTransportError):
            event = self.egress.blocked[-1] if self.egress.blocked else None
            reason = event.reason if event is not None else denied.reason
            return ScopeDeniedError(denied.url, reason, "")
        status = _http_status(exc)
        if status is None:
            status = next((s for s in reversed(statuses) if s >= 400), None)
        if status in (401, 403):
            return McpError("unauthorized", f"o servidor recusou a credencial (HTTP {status})")
        if status is not None:
            return McpError("http_error", f"HTTP {status}")
        if _find(exc, ResponseTooLargeError) is not None:
            limit = self.profile.execution.max_response_bytes
            return McpError("response_too_large", f"resposta acima de {limit} bytes")
        if _find(exc, TimeoutError) is not None or _find(exc, httpx2.TimeoutException) is not None:
            return McpError("timeout", "sem resposta no tempo do perfil")
        if _find(exc, httpx2.TransportError) is not None:
            return McpError("connect_error", "não foi possível conectar ao servidor")
        mcp_error = _find(exc, MCPError)
        if isinstance(mcp_error, MCPError):
            return McpError("protocol_error", f"{mcp_error.code}: {mcp_error.message}")
        return McpError("protocol_error", type(exc).__name__)
