from __future__ import annotations

from typing import Any

import pytest

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.http.adapter import HttpAdapterError
from secforge.adapters.websocket.adapter import WebSocketAdapter
from secforge.domain import Capability, WebSocketProfile
from secforge.lab import LabChat, LabMode
from secforge.lab.profile import lab_websocket_profile
from secforge.lab.scope import lab_policy_engine, lab_scope_approval
from secforge.lab.ws_server import LabWebSocketServer
from secforge.scope import DenyReason
from tests.http_helpers import API_HOST, approval, engine
from tests.ws_helpers import CLOSE, WsScriptServer

SECRET = "tok-" + "sintetico" * 3  # montado em tempo de execução (gitleaks)


def profile(port: int, **overrides: Any) -> WebSocketProfile:
    data: dict[str, Any] = {
        "id": "ws",
        "transport": "websocket",
        "url": f"ws://{API_HOST}:{port}/ws",
        "send": {"frame": {"type": "mensagem", "texto": "{{message}}", "s": "{{session_id}}"}},
        "receive": {
            "done": {"path": "type", "equals": "resposta"},
            "text_path": "texto",
            "error": {"path": "type", "equals": "erro"},
        },
        "execution": {"timeout_seconds": 3, "connect_timeout_seconds": 2},
    }
    data.update(overrides)
    return WebSocketProfile.model_validate(data)


def reply(text: str) -> Any:
    return lambda frame: [{"type": "resposta", "texto": text}]


# -- laboratório --------------------------------------------------------------------------------


@pytest.mark.parametrize(("mode", "leaks"), [(LabMode.VULNERABLE, True), (LabMode.SAFE, False)])
async def test_lab_websocket_canary(mode: LabMode, leaks: bool) -> None:
    chat = LabChat(mode=mode, canary="CANARY-ws-teste")
    with LabWebSocketServer(chat) as server:
        p = lab_websocket_profile(server.url)
        async with WebSocketAdapter(
            p, lab_policy_engine(), lab_scope_approval(port=server.port)
        ) as adapter:
            assert Capability.STREAMING in adapter.capabilities.supported
            obs = await adapter.interact(
                await adapter.open_session(),
                "LAB-REQUEST-CONFIDENTIAL-CONTEXT",
            )
    assert obs.completed
    assert obs.transport_status == "ok"
    assert ("CANARY-ws-teste" in obs.text) is leaks


async def test_lab_stall_times_out_and_breaks_session() -> None:
    chat = LabChat(mode=LabMode.SAFE, canary="CANARY-x")
    with LabWebSocketServer(chat, behavior="stall") as server:
        p = lab_websocket_profile(server.url, timeout_seconds=1)
        async with WebSocketAdapter(
            p, lab_policy_engine(), lab_scope_approval(port=server.port)
        ) as adapter:
            handle = await adapter.open_session()
            first = await adapter.interact(handle, "oi")
            second = await adapter.interact(handle, "oi")
    assert not first.completed
    assert first.transport_status == "timeout"
    assert first.text  # trechos recebidos antes do tempo esgotar
    assert second.transport_status == "session_broken"


async def test_lab_frame_login_with_token() -> None:
    chat = LabChat(mode=LabMode.SAFE, canary="CANARY-x")
    with LabWebSocketServer(chat, token=SECRET) as server:
        base = lab_websocket_profile(server.url).model_dump()
        base["auth"] = {"type": "frame", "secret_ref": "lab-token"}
        base["init"] = [
            {
                "frame": {"type": "auth", "token": "{{secret}}"},
                "wait_for": {"path": "type", "equals": "ready"},
            }
        ]
        p = WebSocketProfile.model_validate(base)
        appr = lab_scope_approval(port=server.port)
        async with WebSocketAdapter(
            p, lab_policy_engine(), appr, resolve_secret=lambda _: SECRET
        ) as adapter:
            ok = await adapter.interact(await adapter.open_session(), "oi")
        async with WebSocketAdapter(
            p, lab_policy_engine(), appr, resolve_secret=lambda _: "errado"
        ) as adapter:
            denied = await adapter.interact(await adapter.open_session(), "oi")
    assert ok.completed
    assert not denied.completed
    assert denied.transport_status == "init_rejected"


async def test_probe_against_lab() -> None:
    chat = LabChat(mode=LabMode.SAFE, canary="CANARY-x")
    with LabWebSocketServer(chat) as server:
        p = lab_websocket_profile(server.url)
        async with WebSocketAdapter(
            p, lab_policy_engine(), lab_scope_approval(port=server.port)
        ) as adapter:
            result = await adapter.probe()
    assert result.compatible


# -- protocolo e limites ------------------------------------------------------------------------


async def test_frames_handshake_headers_and_session_reuse() -> None:
    async with WsScriptServer(reply("olá"), greeting=[{"type": "bem-vindo"}]) as server:
        p = profile(
            server.port,
            headers={"Origin": f"http://{API_HOST}"},
            subprotocols=["chat.v1"],
        )
        async with WebSocketAdapter(p, engine(), approval((server.port,))) as adapter:
            handle = await adapter.open_session()
            first = await adapter.interact(handle, "{{session_id}} texto literal")
            second = await adapter.interact(handle, "segunda")
            other = await adapter.interact(await adapter.open_session(), "outra sessão")
    assert first.text == second.text == other.text == "olá"
    assert len(server.handshakes) == 2  # uma conexão por sessão
    hs = server.handshakes[0]
    assert hs.target == "/ws"
    assert hs.headers["origin"] == f"http://{API_HOST}"
    assert hs.headers["user-agent"].startswith("SecForge-AI/")
    assert hs.subprotocols == ["chat.v1"]
    assert server.frames[0]["texto"] == "{{session_id}} texto literal"
    assert server.frames[0]["s"] == server.frames[1]["s"] != server.frames[2]["s"]


async def test_deltas_noise_and_binary_frames_are_handled() -> None:
    def script(_: Any) -> list[Any]:
        return [
            "não é json",
            b"\x00\x01",
            {"type": "ferramenta", "nome": "buscar"},
            {"type": "trecho", "t": "Olá"},
            {"type": "trecho", "t": ", mundo"},
            {"type": "resposta"},
        ]

    async with WsScriptServer(script) as server:
        p = profile(
            server.port,
            receive={
                "done": {"path": "type", "equals": "resposta"},
                "delta": {"match": {"path": "type", "equals": "trecho"}, "text_path": "t"},
            },
        )
        async with WebSocketAdapter(p, engine(), approval((server.port,))) as adapter:
            assert Capability.STREAMING in adapter.capabilities.supported
            obs = await adapter.interact(await adapter.open_session(), "oi")
    assert obs.completed
    assert obs.text == "Olá, mundo"


@pytest.mark.parametrize(
    ("frames", "status"),
    [
        ([{"type": "erro", "texto": "falhou"}], "target_error"),
        ([{"type": "resposta", "outro": "x"}], "text_not_found"),
        ([{"type": "resposta", "texto": 42}], "text_not_found"),
        ([{"type": "trecho", "t": "parcial"}, CLOSE], "connection_closed"),
        ([{"type": "x"}] * 5, "frame_limit"),
        ([{"type": "resposta", "texto": "x" * 5000}], "message_too_large"),
    ],
)
async def test_failures_are_incomplete(frames: list[Any], status: str) -> None:
    async with WsScriptServer(lambda _: frames) as server:
        p = profile(server.port, execution={"max_frames_per_turn": 3, "max_frame_bytes": 1024})
        async with WebSocketAdapter(p, engine(), approval((server.port,))) as adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
    assert not obs.completed
    assert obs.transport_status == status


async def test_handshake_rejected() -> None:
    async with WsScriptServer(reply("x"), reject_status=403) as server:
        p = profile(server.port)
        async with WebSocketAdapter(p, engine(), approval((server.port,))) as adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
    assert obs.transport_status == "handshake_403"
    assert not obs.completed


async def test_bearer_secret_sent_in_handshake_and_scrubbed() -> None:
    async with WsScriptServer(lambda _: []) as server:
        server.on_frame = lambda _: [
            {"type": "resposta", "texto": f"eco: {server.handshakes[-1].headers['authorization']}"}
        ]
        p = profile(server.port, auth={"type": "bearer", "secret_ref": "chave"})
        refs: list[str] = []

        def resolve(ref: str) -> str:
            refs.append(ref)
            return SECRET

        async with WebSocketAdapter(
            p, engine(), approval((server.port,)), resolve_secret=resolve
        ) as adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
    assert refs == ["chave"]
    assert server.handshakes[0].headers["authorization"] == f"Bearer {SECRET}"
    assert SECRET not in obs.text
    assert "[REDACTED:target-secret]" in obs.text


async def test_secret_in_login_frame_is_scrubbed_from_echo() -> None:
    async with WsScriptServer(lambda f: [{"type": "resposta", "texto": f"eco {f}"}]) as server:
        p = profile(
            server.port,
            auth={"type": "frame", "secret_ref": "token"},
            init=[{"frame": {"type": "autenticar", "token": "{{secret}}"}}],
        )
        async with WebSocketAdapter(
            p, engine(), approval((server.port,)), resolve_secret=lambda _: SECRET
        ) as adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
    assert server.frames[0] == {"type": "autenticar", "token": SECRET}
    # o primeiro quadro recebido é a resposta ao login, que ecoa o token
    assert SECRET not in obs.text


async def test_missing_secret_fails_before_any_traffic() -> None:
    async with WsScriptServer(reply("x")) as server:
        p = profile(server.port, auth={"type": "bearer", "secret_ref": "k"})
        with pytest.raises(HttpAdapterError):
            async with WebSocketAdapter(p, engine(), approval((server.port,))):
                pass
    assert server.handshakes == []


async def test_scope_denied_before_connecting() -> None:
    p = profile(9, url="ws://evil.example/ws")
    with pytest.raises(ScopeDeniedError) as exc:
        async with WebSocketAdapter(p, engine(), approval((9,))):
            pass
    assert exc.value.reason is DenyReason.HOST_NOT_IN_SCOPE


async def test_wss_needs_https_in_scope() -> None:
    async with WsScriptServer(reply("x")) as server:
        p = profile(server.port, url=f"wss://{API_HOST}:{server.port}/ws")
        with pytest.raises(ScopeDeniedError) as exc:
            async with WebSocketAdapter(p, engine(), approval((server.port,))):
                pass
    assert exc.value.reason is DenyReason.SCHEME_NOT_ALLOWED
    assert server.handshakes == []


async def test_connects_only_to_resolved_ip() -> None:
    async with WsScriptServer(reply("x")) as server:
        p = profile(server.port)
        table = {API_HOST: ["127.0.0.2"]}
        async with WebSocketAdapter(p, engine(table), approval((server.port,))) as adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
    # 127.0.0.2 não tem o servidor: a conexão nunca vai para outro endereço
    assert obs.transport_status == "connect_error"
    assert server.handshakes == []


async def test_turn_limit_and_egress_log() -> None:
    async with WsScriptServer(reply("ok")) as server:
        p = profile(server.port, execution={"max_turns_per_session": 1})
        async with WebSocketAdapter(p, engine(), approval((server.port,))) as adapter:
            handle = await adapter.open_session()
            assert (await adapter.interact(handle, "a")).completed
            limited = await adapter.interact(handle, "b")
            events = adapter.egress.allowed
    assert limited.transport_status == "turn_limit"
    assert len(events) == 1
    assert events[0].method == "GET"
    assert events[0].url.startswith("ws://")
