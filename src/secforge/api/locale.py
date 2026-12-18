"""Idioma das mensagens da API por requisição, a partir de ``Accept-Language`` (ADR-0041)."""

from __future__ import annotations

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from secforge.i18n import parse_accept_language, process_locale, use_locale


class LocaleMiddleware:
    """Define o idioma da requisição e o devolve em ``Content-Language``.

    ASGI puro e a camada mais externa: o idioma vale também para as respostas de erro das camadas
    internas (host, origem, token). Sem ``Accept-Language`` suportado, vale o idioma do processo.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        header = None
        for name, value in scope.get("headers", []):
            if name == b"accept-language":
                header = value.decode("latin-1")
                break
        locale = parse_accept_language(header) or process_locale()

        async def send_with_language(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Content-Language"] = locale
                headers.add_vary_header("Accept-Language")
            await send(message)

        with use_locale(locale):
            await self.app(scope, receive, send_with_language)
