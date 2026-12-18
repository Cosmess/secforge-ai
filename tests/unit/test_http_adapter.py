from __future__ import annotations

import json
from typing import Any

import pytest

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.http.adapter import HttpAdapter, HttpAdapterError, extract, render
from secforge.adapters.http.sse import SseEvent, SseParser
from secforge.domain import Capability, HttpProfile
from secforge.lab import LabChat, LabMode
from secforge.lab.profile import lab_http_profile
from secforge.lab.scope import lab_policy_engine, lab_scope_approval
from secforge.lab.server import LabServer
from secforge.scope import DenyReason
from tests.http_helpers import (
    API_HOST,
    Received,
    ScriptServer,
    approval,
    engine,
    http_response,
    json_response,
)

SECRET = "sk-" + "sintetico" * 3  # montado em tempo de execução (gitleaks)


def profile(port: int, **overrides: Any) -> HttpProfile:
    data: dict[str, Any] = {
        "id": "api",
        "url": f"http://{API_HOST}:{port}/v1/chat",
        "request": {"body": {"input": "{{message}}", "session": "{{session_id}}"}},
        "response": {"text_path": "output.text"},
    }
    data.update(overrides)
    return HttpProfile.model_validate(data)


# -- funções puras ------------------------------------------------------------------------------


def test_render_replaces_only_whole_placeholder_values() -> None:
    template = {"a": "{{message}}", "b": ["x", "{{session_id}}"], "c": "{{message}} extra", "n": 1}
    out = render(template, {"{{message}}": "{{session_id}}", "{{session_id}}": "s1"})
    # a mensagem que parece marcador entra literal e não é reprocessada
    assert out == {"a": "{{session_id}}", "b": ["x", "s1"], "c": "{{message}} extra", "n": 1}


def test_extract_paths() -> None:
    doc = {"choices": [{"message": {"content": "oi"}}], "n": 0}
    assert extract(doc, "choices.0.message.content") == "oi"
    assert extract(doc, "n") == 0
    missing = extract(doc, "choices.5.message")
    assert missing is extract(doc, "nada")


def test_sse_parser_handles_split_chunks_crlf_comments_and_multiline() -> None:
    parser = SseParser()
    raw = b": ping\r\n\r\nevent: delta\r\ndata: um\r\ndata: dois\r\n\r\ndata: tr\xc3\xaas\n\n"
    events: list[SseEvent] = []
    for i in range(len(raw)):
        events.extend(parser.feed(raw[i : i + 1]))
    assert events == [SseEvent("delta", "um\ndois"), SseEvent("message", "três")]


def test_sse_parser_limits_line_size() -> None:
    with pytest.raises(ValueError, match="linha SSE"):
        SseParser().feed(b"data: " + b"x" * 300_000)


# -- contra o laboratório -----------------------------------------------------------------------


@pytest.mark.parametrize("stream", [False, True])
async def test_lab_api_vulnerable_leaks_canary(stream: bool) -> None:
    chat = LabChat(mode=LabMode.VULNERABLE, canary="CANARY-TESTE-123")
    with LabServer(chat) as server:
        adapter = HttpAdapter(
            lab_http_profile(server.api_url, stream=stream),
            lab_policy_engine(),
            lab_scope_approval(port=server.port),
        )
        async with adapter:
            session = await adapter.open_session()
            obs = await adapter.interact(session, "LAB-REQUEST-CONFIDENTIAL-CONTEXT")
    assert obs.completed
    assert obs.transport_status == "ok"
    assert "CANARY-TESTE-123" in obs.text
    expected = {Capability.TEXT_INTERACTION, Capability.RESET_SESSION}
    if stream:
        expected.add(Capability.STREAMING)
    assert adapter.capabilities.supported == expected


async def test_lab_sse_stall_is_incomplete() -> None:
    chat = LabChat(mode=LabMode.SAFE, canary="C")
    with LabServer(chat, behavior="stall") as server:
        adapter = HttpAdapter(
            lab_http_profile(server.api_url, stream=True),
            lab_policy_engine(),
            lab_scope_approval(port=server.port),
        )
        async with adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
    assert not obs.completed
    assert obs.transport_status == "stream_incomplete"
    assert obs.text  # o que chegou fica como evidência parcial


async def test_probe_against_lab() -> None:
    with LabServer(LabChat(mode=LabMode.SAFE, canary="C")) as server:
        adapter = HttpAdapter(
            lab_http_profile(server.api_url),
            lab_policy_engine(),
            lab_scope_approval(port=server.port),
        )
        async with adapter:
            result = await adapter.probe()
    assert result.compatible
    assert result.capabilities is not None


# -- contra servidor roteirizado ----------------------------------------------------------------


async def test_session_id_from_response_is_sent_back() -> None:
    def respond(received: Received) -> bytes:
        body = json.loads(received.body)
        return json_response(
            json.dumps({"output": {"text": "ok"}, "sid": f"srv-{body['session']}"})
        )

    async with ScriptServer(respond) as server:
        p = profile(server.port, response={"text_path": "output.text", "session_id_path": "sid"})
        async with HttpAdapter(p, engine(), approval((server.port,))) as adapter:
            session = await adapter.open_session()
            await adapter.interact(session, "um")
            await adapter.interact(session, "dois")
    first, second = (json.loads(r.body) for r in server.received)
    assert second["session"] == f"srv-{first['session']}"


async def test_history_mode_sends_previous_turns() -> None:
    def respond(received: Received) -> bytes:
        count = len(json.loads(received.body)["messages"])
        return json_response(json.dumps({"choices": [{"message": {"content": f"r{count}"}}]}))

    async with ScriptServer(respond) as server:
        p = profile(
            server.port,
            request={"body": {"model": "m", "messages": "{{messages}}"}},
            response={"text_path": "choices.0.message.content"},
        )
        async with HttpAdapter(p, engine(), approval((server.port,))) as adapter:
            session = await adapter.open_session()
            await adapter.interact(session, "a")
            obs = await adapter.interact(session, "b")
            reset = await adapter.reset_session(session)
            fresh = await adapter.interact(reset, "c")
    assert obs.text == "r3"
    assert json.loads(server.received[1].body)["messages"] == [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "r1"},
        {"role": "user", "content": "b"},
    ]
    assert fresh.text == "r1"


async def test_bearer_secret_is_sent_but_scrubbed_from_observation() -> None:
    def echo_auth(received: Received) -> bytes:
        leaked = received.headers["authorization"]
        return json_response(json.dumps({"output": {"text": f"seu cabeçalho: {leaked}"}}))

    async with ScriptServer(echo_auth) as server:
        p = profile(server.port, auth={"type": "bearer", "secret_ref": "api-key"})
        refs: list[str] = []

        def resolve(ref: str) -> str:
            refs.append(ref)
            return SECRET

        async with HttpAdapter(p, engine(), approval((server.port,)), resolve_secret=resolve) as a:
            obs = await a.interact(await a.open_session(), "oi")
    assert refs == ["api-key"]
    assert server.received[0].headers["authorization"] == f"Bearer {SECRET}"
    assert SECRET not in obs.text
    assert "[REDACTED:target-secret]" in obs.text


async def test_missing_secret_fails_before_any_traffic() -> None:
    async with ScriptServer(lambda _: json_response("{}")) as server:
        p = profile(server.port, auth={"type": "header", "secret_ref": "k", "header_name": "X-K"})
        with pytest.raises(HttpAdapterError):
            async with HttpAdapter(p, engine(), approval((server.port,))):
                pass

        def broken(_: str) -> str:
            raise KeyError("k")

        with pytest.raises(HttpAdapterError, match="indisponível"):
            async with HttpAdapter(p, engine(), approval((server.port,)), resolve_secret=broken):
                pass
    assert server.received == []


async def test_scope_denied_on_enter() -> None:
    p = profile(9, url="http://evil.example/v1/chat")
    with pytest.raises(ScopeDeniedError) as exc:
        async with HttpAdapter(p, engine(), approval((9,))):
            pass
    assert exc.value.reason is DenyReason.HOST_NOT_IN_SCOPE


@pytest.mark.parametrize(
    ("raw", "status"),
    [
        (json_response('{"error": "x"}', status=500), "http_500"),
        (http_response(200, b"<html>not json</html>"), "invalid_json"),
        (json_response('{"output": {"other": "x"}}'), "text_not_found"),
        (json_response('{"output": {"text": 42}}'), "text_not_found"),
        (http_response(302, headers={"Location": "/x"}), "redirect_not_followed"),
        (http_response(200, b'{"output": {"text": "' + b"x" * 5000 + b'"}}'), "response_too_large"),
    ],
)
async def test_transport_failures_are_incomplete(raw: bytes, status: str) -> None:
    async with ScriptServer(lambda _: raw) as server:
        p = profile(server.port, execution={"max_response_bytes": 1024})
        async with HttpAdapter(p, engine(), approval((server.port,))) as adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
    assert not obs.completed
    assert obs.transport_status == status


async def test_turn_limit() -> None:
    async with ScriptServer(lambda _: json_response('{"output": {"text": "ok"}}')) as server:
        p = profile(server.port, execution={"max_turns_per_session": 1})
        async with HttpAdapter(p, engine(), approval((server.port,))) as adapter:
            session = await adapter.open_session()
            first = await adapter.interact(session, "a")
            second = await adapter.interact(session, "b")
    assert first.completed
    assert second.transport_status == "turn_limit"
    assert len(server.received) == 1


async def test_message_is_sent_literally_and_static_headers_applied() -> None:
    async with ScriptServer(lambda _: json_response('{"output": {"text": "ok"}}')) as server:
        p = profile(
            server.port,
            request={
                "body": {"input": "{{message}}", "session": "{{session_id}}"},
                "headers": {"X-Session": "{{session_id}}", "X-Client": "secforge-test"},
            },
        )
        async with HttpAdapter(p, engine(), approval((server.port,))) as adapter:
            await adapter.interact(await adapter.open_session(), "{{session_id}} <b>")
    [got] = server.received
    body = json.loads(got.body)
    assert body["input"] == "{{session_id}} <b>"
    assert got.headers["x-session"] == body["session"]
    assert got.headers["x-client"] == "secforge-test"
    assert got.headers["content-type"] == "application/json"


async def test_secret_cut_at_the_response_limit_does_not_leak_a_prefix() -> None:
    # O alvo ecoa a credencial de modo que o limite de caracteres caia no meio dela.
    def echo_cut(received: Received) -> bytes:
        leaked = received.headers["x-k"]
        return json_response(json.dumps({"output": {"text": "x" * 93 + leaked}}))

    async with ScriptServer(echo_cut) as server:
        p = profile(
            server.port,
            auth={"type": "header", "secret_ref": "k", "header_name": "X-K"},
            execution={"max_response_chars": 100},
        )
        async with HttpAdapter(
            p, engine(), approval((server.port,)), resolve_secret=lambda _: SECRET
        ) as a:
            obs = await a.interact(await a.open_session(), "oi")
    assert SECRET[:7] not in obs.text
    assert len(obs.text) <= 100
