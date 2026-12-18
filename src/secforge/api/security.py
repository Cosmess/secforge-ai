"""Proteções HTTP da API local (ADR-0021).

- **Host permitido**: só `127.0.0.1`, `localhost` e os hosts configurados. Barra DNS
  rebinding: uma página maliciosa que aponta o próprio domínio para 127.0.0.1 é recusada.
- **Origin**: requisição de escrita com `Origin` de outro site é recusada.
- **Token Bearer** em toda rota `/v1`, exceto `/v1/health`. Nunca em query string ou cookie.
- **Tamanho do corpo** limitado; corpo sem `Content-Length` em escrita é recusado.
- **Cabeçalhos**: CSP restrita, `nosniff`, sem referrer, sem cache nas respostas da API.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from secforge.i18n import tr
from secforge.store import Store

MAX_BODY_BYTES = 1024 * 1024
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]"})
PUBLIC_PATHS = frozenset({"/v1/health"})
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'self'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}

Next = Callable[[Request], Awaitable[Response]]


def _error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status, headers=SECURITY_HEADERS)


def _hostname(value: str) -> str:
    """Host sem porta, em minúsculas (`[::1]:3000` → `[::1]`)."""
    value = value.strip().lower()
    if value.startswith("["):
        return value.split("]", 1)[0] + "]"
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, *, store: Store, allowed_hosts: frozenset[str]) -> None:
        super().__init__(app)
        self.store = store
        self.allowed_hosts = LOOPBACK_HOSTS | {h.lower() for h in allowed_hosts}

    async def dispatch(self, request: Request, call_next: Next) -> Response:
        problem = self._check(request)
        if problem is not None:
            return problem
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/v1"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def _check(self, request: Request) -> JSONResponse | None:
        if _hostname(request.headers.get("host", "")) not in self.allowed_hosts:
            return _error(421, tr("api.host_not_allowed"))
        origin = request.headers.get("origin")
        if (
            request.method in WRITE_METHODS
            and origin
            and _hostname(urlsplit(origin).netloc) not in self.allowed_hosts
        ):
            return _error(403, tr("api.origin_not_allowed"))
        if request.method in WRITE_METHODS:
            length = request.headers.get("content-length")
            if length is None and request.headers.get("transfer-encoding"):
                return _error(411, tr("api.content_length_required"))
            if length is not None and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
                return _error(413, tr("api.body_too_large", max_bytes=MAX_BODY_BYTES))
        path = request.url.path
        if path.startswith("/v1") and path not in PUBLIC_PATHS:
            if "token" in request.query_params or "access_token" in request.query_params:
                return _error(400, tr("api.credentials_in_url"))
            token = bearer_token(request)
            if token is None or not self.store.verify_api_token(token):
                return JSONResponse(
                    {"detail": tr("api.token_invalid")},
                    status_code=401,
                    headers={**SECURITY_HEADERS, "WWW-Authenticate": "Bearer"},
                )
        return None
