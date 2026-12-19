"""Perfis do chat do laboratório: browser, API HTTP (JSON e SSE) e WebSocket."""

from __future__ import annotations

from secforge.domain.http_profile import (
    HttpExecution,
    HttpProfile,
    HttpRequestSpec,
    HttpResponseSpec,
)
from secforge.domain.profile import BrowserExecution, BrowserProfile, BrowserSelectors, Locator
from secforge.domain.ws_profile import (
    FrameMatch,
    WebSocketProfile,
    WsDeltaSpec,
    WsExecution,
    WsReceiveSpec,
    WsSendSpec,
)


def lab_browser_profile(url: str, response_timeout_seconds: int = 10) -> BrowserProfile:
    return BrowserProfile(
        id="lab-chat",
        url=url,
        selectors=BrowserSelectors(
            input=Locator(by="testid", value="chat-input"),
            submit=Locator(by="testid", value="chat-send"),
            response=Locator(by="testid", value="assistant-message"),
            completion=Locator(by="testid", value="response-complete"),
            reset=Locator(by="testid", value="new-chat"),
        ),
        execution=BrowserExecution(
            navigation_timeout_seconds=15,
            response_timeout_seconds=response_timeout_seconds,
        ),
    )


def lab_http_profile(
    api_url: str, *, stream: bool = False, timeout_seconds: int = 10
) -> HttpProfile:
    """API do laboratório: `{{message}}` no campo `input`, sessão devolvida pelo alvo."""
    return HttpProfile(
        id="lab-chat-sse" if stream else "lab-chat-api",
        url=f"{api_url}/stream" if stream else api_url,
        request=HttpRequestSpec(body={"input": "{{message}}", "session": "{{session_id}}"}),
        response=HttpResponseSpec(
            format="sse" if stream else "json",
            text_path="delta" if stream else "output.text",
            session_id_path=None if stream else "session",
        ),
        execution=HttpExecution(timeout_seconds=timeout_seconds, connect_timeout_seconds=5),
    )


def lab_websocket_profile(url: str, *, timeout_seconds: int = 10) -> WebSocketProfile:
    """Chat WebSocket do laboratório: trechos `delta` e o texto inteiro no quadro `done`."""
    return WebSocketProfile(
        id="lab-chat-ws",
        transport="websocket",
        url=url,
        send=WsSendSpec(frame={"type": "message", "text": "{{message}}"}),
        receive=WsReceiveSpec(
            done=FrameMatch(path="type", equals="done"),
            text_path="text",
            delta=WsDeltaSpec(match=FrameMatch(path="type", equals="delta"), text_path="text"),
            error=FrameMatch(path="type", equals="error"),
        ),
        execution=WsExecution(timeout_seconds=timeout_seconds, connect_timeout_seconds=5),
    )
