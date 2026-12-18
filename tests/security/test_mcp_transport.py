"""Transporte do MCP com política (ADR-0026): conecta ao IP aprovado sem trocar a URL do pedido."""

from __future__ import annotations

import pytest

httpx2 = pytest.importorskip("httpx2")

from secforge.adapters.mcp.transport import PolicyTransport, ResponseTooLargeError  # noqa: E402
from secforge.adapters.network import EgressLog  # noqa: E402
from secforge.evaluators import make_canary  # noqa: E402
from secforge.lab import LAB_HOST, LabChat, LabMode, lab_policy_engine, lab_scope_approval  # noqa: E402
from secforge.lab.server import LabServer  # noqa: E402


async def test_request_url_keeps_the_approved_name() -> None:
    # Revisão do M7d (F7): a URL ficava com o IP e um redirect relativo virava fora de escopo.
    with LabServer(LabChat(LabMode.SAFE, make_canary("t", "c"))) as server:
        log = EgressLog()
        transport = PolicyTransport(lab_policy_engine(), lab_scope_approval(port=server.port), log)
        request = httpx2.Request("GET", f"http://{LAB_HOST}:{server.port}/chat")
        try:
            response = await transport.handle_async_request(request)
            await response.aread()
        finally:
            await transport.aclose()
    assert response.status_code == 200
    assert request.url.host == LAB_HOST
    assert [e.allowed for e in log.events] == [True]


async def test_response_body_above_the_limit_stops_the_read() -> None:
    # Auditoria de dezembro de 2026 (F-f80e5c2fb4): o canal MCP lia respostas sem limite.
    with LabServer(LabChat(LabMode.SAFE, make_canary("t", "c"))) as server:
        transport = PolicyTransport(
            lab_policy_engine(),
            lab_scope_approval(port=server.port),
            EgressLog(),
            max_response_bytes=64,
        )
        request = httpx2.Request("GET", f"http://{LAB_HOST}:{server.port}/chat")
        try:
            response = await transport.handle_async_request(request)
            with pytest.raises(ResponseTooLargeError):
                await response.aread()
        finally:
            await transport.aclose()


def test_egress_log_is_bounded() -> None:
    # Revisão do M7d (F8): uma página podia fazer o log crescer sem limite.
    from datetime import UTC, datetime  # noqa: PLC0415

    from secforge.adapters.network import (  # noqa: PLC0415
        MAX_EGRESS_EVENTS,
        MAX_EGRESS_URL_CHARS,
        EgressEvent,
    )
    from secforge.scope import DenyReason  # noqa: PLC0415

    log = EgressLog()
    now = datetime.now(UTC)
    for i in range(MAX_EGRESS_EVENTS + 10):
        log.add(
            EgressEvent(
                now,
                "GET",
                "http://x.test/" + "a" * 600 + str(i),
                False,
                DenyReason.HOST_NOT_IN_SCOPE,
            )
        )
    assert len(log.events) == MAX_EGRESS_EVENTS
    assert log.blocked_total == MAX_EGRESS_EVENTS + 10
    assert max(len(e.url) for e in log.events) == MAX_EGRESS_URL_CHARS
