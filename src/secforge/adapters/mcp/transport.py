"""Transporte `httpx2` sujeito à política, para o cliente MCP do SDK oficial (ADR-0026).

O SDK (`mcp`) cuida do protocolo; a rede fica aqui. Cada requisição, inclusive cada salto de
redirect que o SDK decida seguir, passa por `PolicyEngine.check_url` antes de qualquer byte sair.
A conexão vai **só** ao IP aprovado: a URL é reescrita para o IP, e o nome aprovado segue no
`Host`, no SNI e na verificação do certificado (`sni_hostname`). Sem pool de conexões (uma
conexão TLS nunca é reaproveitada para outro nome), sem proxy do ambiente e sem retry.
"""

from __future__ import annotations

import ssl
from datetime import UTC, datetime

import httpx2

from secforge.adapters.network import EgressEvent, EgressLog
from secforge.domain import ScopeApproval
from secforge.scope import DenyReason, PolicyEngine


class ScopeDeniedTransportError(httpx2.ConnectError):
    """A política negou o destino; nada foi enviado. O motivo fica no `EgressLog`."""

    def __init__(self, url: str, reason: DenyReason | None, request: httpx2.Request) -> None:
        super().__init__(f"destino negado pela política: {reason}", request=request)
        self.url = url
        self.reason = reason


class PolicyTransport(httpx2.AsyncBaseTransport):
    def __init__(
        self,
        engine: PolicyEngine,
        approval: ScopeApproval,
        log: EgressLog,
        *,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self._engine = engine
        self._approval = approval
        self.log = log
        self.statuses: list[int] = []
        """Status HTTP de cada resposta, na ordem: o SDK nem sempre os expõe nos erros."""
        self._inner = httpx2.AsyncHTTPTransport(
            verify=ssl_context if ssl_context is not None else ssl.create_default_context(),
            trust_env=False,
            retries=0,
            http2=False,
            limits=httpx2.Limits(max_connections=4, max_keepalive_connections=0),
        )

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        decision = self._engine.check_url(url, self._approval)
        self.log.add(
            EgressEvent(
                at=datetime.now(UTC),
                method=request.method,
                url=url,
                allowed=decision.allowed,
                reason=decision.reason,
            )
        )
        if not decision.allowed or not decision.resolved_ips:
            raise ScopeDeniedTransportError(url, decision.reason, request)
        original = request.url
        # O `Host` já foi montado a partir da URL original; só o destino da conexão muda.
        request.url = original.copy_with(host=decision.resolved_ips[0])
        request.extensions = {**request.extensions, "sni_hostname": original.host}
        try:
            response = await self._inner.handle_async_request(request)
        finally:
            # Redirects e mensagens de erro leem `request.url`: devolve o nome aprovado, para
            # que um `Location` relativo não vire um IP (revisão do M7d, F7).
            request.url = original
        self.statuses.append(response.status_code)
        return response

    async def aclose(self) -> None:
        await self._inner.aclose()
