from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from secforge.domain import HttpProfile, TargetDefinition, WebSocketProfile
from secforge.domain.ws_profile import policy_url


def ws(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "chat-ws",
        "transport": "websocket",
        "url": "wss://chat.example.com/ws",
        "send": {"frame": {"type": "mensagem", "texto": "{{message}}"}},
        "receive": {"done": {"path": "type", "equals": "resposta"}, "text_path": "texto"},
    }
    data.update(overrides)
    return data


def target(profile: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "alvo",
        "name": "Chat",
        "channel": "http",
        "environment": "staging",
        "base_url": "https://chat.example.com",
        "owner": "Equipe",
        "http_profile": profile,
    }
    data.update(overrides)
    return data


def test_minimal_profile_and_policy_url() -> None:
    p = WebSocketProfile.model_validate(ws())
    assert p.policy_url == "https://chat.example.com/ws"
    assert policy_url("ws://h:8080/x?a=1") == "http://h:8080/x?a=1"
    assert policy_url("https://h/x") == "https://h/x"


def test_target_discriminates_transport_and_keeps_old_http_profiles() -> None:
    t = TargetDefinition.model_validate(target(ws()))
    assert isinstance(t.http_profile, WebSocketProfile)
    roundtrip = TargetDefinition.model_validate_json(t.model_dump_json())
    assert roundtrip == t
    old = {
        "id": "api",
        "url": "https://chat.example.com/v1",
        "request": {"body": {"m": "{{message}}"}},
        "response": {"text_path": "a"},
    }
    legacy = TargetDefinition.model_validate(target(old))
    assert isinstance(legacy.http_profile, HttpProfile)
    assert legacy.http_profile.transport == "http"


def test_target_origin_maps_ws_to_http() -> None:
    TargetDefinition.model_validate(
        target(ws(url="ws://chat.example.com/ws"), base_url="http://chat.example.com")
    )
    with pytest.raises(ValidationError, match="mesma origem"):
        TargetDefinition.model_validate(target(ws(url="wss://outro.example.com/ws")))
    with pytest.raises(ValidationError, match="mesma origem"):
        TargetDefinition.model_validate(target(ws(url="ws://chat.example.com/ws")))


def test_target_secret_ref_must_be_registered() -> None:
    auth = {"type": "bearer", "secret_ref": "chave"}
    with pytest.raises(ValidationError, match="secret_refs"):
        TargetDefinition.model_validate(target(ws(auth=auth)))
    TargetDefinition.model_validate(target(ws(auth=auth), secret_refs=["chave"]))


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"url": "https://chat.example.com/ws"}, "ws ou wss"),
        ({"url": "wss://chat.example.com/ws#x"}, "fragmento"),
        ({"send": {"frame": {"texto": "oi"}}}, "exatamente um"),
        ({"send": {"frame": {"a": "{{message}}", "b": "{{message}}"}}}, "exatamente um"),
        ({"send": {"frame": ["{{message}}"]}}, "objeto JSON"),
        ({"send": {"frame": {"{{message}}": "x"}}}, "chaves"),
        ({"send": {"frame": {"m": "{{message}}", "s": "{{secret}}"}}}, "secret"),
        ({"receive": {"done": {"path": "type", "equals": "fim"}}}, "text_path"),
        ({"headers": {"Cookie": "a=b"}}, "não permitidos"),
        ({"headers": {"Sec-WebSocket-Key": "x"}}, "não permitidos"),
        ({"headers": {"X-Sessao": "{{session_id}}"}}, "marcadores"),
        ({"subprotocols": ["com espaço"]}, "pattern"),
        (
            {
                "auth": {"type": "header", "secret_ref": "k", "header_name": "Origin"},
                "headers": {"Origin": "https://chat.example.com"},
            },
            "autenticação",
        ),
        ({"auth": {"type": "frame", "secret_ref": "k"}}, "exatamente um quadro inicial"),
        (
            {"init": [{"frame": {"type": "autenticar", "token": "{{secret}}"}}]},
            "auth.type: frame",
        ),
        ({"init": [{"frame": {"m": "{{message}}"}}]}, "quadro de envio"),
        ({"execution": {"max_frame_bytes": 10}}, "greater than or equal"),
    ],
)
def test_invalid_profiles(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        WebSocketProfile.model_validate(ws(**overrides))


def test_frame_auth_with_login_frame() -> None:
    p = WebSocketProfile.model_validate(
        ws(
            auth={"type": "frame", "secret_ref": "token"},
            init=[
                {
                    "frame": {"type": "autenticar", "token": "{{secret}}"},
                    "wait_for": {"path": "type", "equals": "autenticado"},
                }
            ],
        )
    )
    assert p.auth.header is None
    assert p.init[0].has_secret
