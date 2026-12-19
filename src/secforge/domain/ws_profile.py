"""Perfil declarativo de um chat acessado por WebSocket (ADR-0042).

Variante de transporte do canal `http`: o alvo continua sendo uma API de chat, mas a conversa
corre em quadros JSON sobre uma conexão WebSocket (RFC 6455) em vez de requisições POST. O
perfil diz **para onde** conectar, **que quadros** enviar e **como reconhecer** a resposta. Não
contém código, expressões, credenciais nem cookies:

- quadros enviados são modelos JSON em que só valores de string **exatamente** iguais a um
  marcador são substituídos (`{{message}}`, `{{session_id}}` e, só no quadro de login,
  `{{secret}}`); não há interpolação dentro de textos;
- quadros recebidos são reconhecidos por igualdade exata de um valor num caminho
  (`type == "resposta"`), sem curingas nem expressões; quadros que não casam são ignorados;
- a credencial aponta para uma **referência** de segredo, enviada no cabeçalho do handshake ou
  num quadro de login; o valor nunca entra em relatório, evidência ou log.

Para a política de escopo, `ws://` equivale a `http://` e `wss://` a `https://`: o handshake é
uma requisição HTTP, e a aprovação do host vale para os dois.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal, Self

from pydantic import (
    Discriminator,
    Field,
    JsonValue,
    StringConstraints,
    Tag,
    field_validator,
    model_validator,
)

from secforge.domain.base import Identifier, StrictModel
from secforge.domain.http_profile import (
    MAX_TEMPLATE_DEPTH,
    MESSAGE,
    SESSION_ID,
    HeaderName,
    HeaderValue,
    HttpProfile,
    ResponsePath,
    _forbidden,
)

SECRET = "{{secret}}"  # noqa: S105 (marcador do modelo, não é segredo)
WS_PLACEHOLDERS = frozenset({MESSAGE, SESSION_ID, SECRET})
MAX_FRAME_TEMPLATE_BYTES = 16 * 1024
WS_SCHEMES = {"ws": "http", "wss": "https"}

MatchValue = Annotated[str, StringConstraints(min_length=1, max_length=128)]
Subprotocol = Annotated[
    str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._~+-]+$")
]


def policy_url(url: str) -> str:
    """URL equivalente para a política de escopo: `ws`→`http`, `wss`→`https`."""
    scheme, sep, rest = url.partition("://")
    mapped = WS_SCHEMES.get(scheme.lower())
    return f"{mapped}{sep}{rest}" if mapped is not None else url


def _placeholders(value: JsonValue, depth: int = 0) -> list[str]:
    if depth > MAX_TEMPLATE_DEPTH:
        raise ValueError(f"modelo de quadro com mais de {MAX_TEMPLATE_DEPTH} níveis")
    if isinstance(value, str):
        return [value] if value in WS_PLACEHOLDERS else []
    if isinstance(value, dict):
        if any(k in WS_PLACEHOLDERS for k in value):
            raise ValueError("marcadores só podem aparecer como valores, nunca como chaves")
        return [p for v in value.values() for p in _placeholders(v, depth + 1)]
    if isinstance(value, list):
        return [p for v in value for p in _placeholders(v, depth + 1)]
    return []


def _frame_template(value: JsonValue) -> list[str]:
    if not isinstance(value, dict):
        raise ValueError("o quadro precisa ser um objeto JSON")
    if len(json.dumps(value).encode("utf-8")) > MAX_FRAME_TEMPLATE_BYTES:
        raise ValueError(f"modelo de quadro maior que {MAX_FRAME_TEMPLATE_BYTES} bytes")
    return _placeholders(value)


class FrameMatch(StrictModel):
    """Reconhece um quadro recebido: o valor em `path` é a string `equals`."""

    path: ResponsePath
    equals: MatchValue


class WsAuth(StrictModel):
    """Credencial do alvo por referência de segredo (ADR-0019).

    `bearer` e `header` vão no handshake; `frame` vai no quadro de login (`init`), no lugar de
    `{{secret}}`, como fazem chats que autenticam depois de abrir a conexão."""

    type: Literal["none", "bearer", "header", "frame"] = "none"
    secret_ref: Identifier | None = None
    header_name: HeaderName | None = None
    """Só com `type: header` (ex.: `X-Api-Key`)."""

    @model_validator(mode="after")
    def _rules(self) -> Self:
        if self.type == "none":
            if self.secret_ref is not None or self.header_name is not None:
                raise ValueError("auth 'none' não aceita secret_ref nem header_name")
            return self
        if self.secret_ref is None:
            raise ValueError(f"auth '{self.type}' exige secret_ref")
        if self.type in ("bearer", "frame") and self.header_name is not None:
            raise ValueError(f"auth '{self.type}' não usa header_name")
        if self.type == "header":
            if self.header_name is None:
                raise ValueError("auth 'header' exige header_name")
            lowered = self.header_name.lower()
            if lowered != "authorization" and _forbidden(lowered):
                raise ValueError(f"cabeçalho '{self.header_name}' não pode levar a credencial")
        return self

    @property
    def header(self) -> str | None:
        if self.type == "bearer":
            return "Authorization"
        if self.type == "header":
            return self.header_name
        return None


class WsInitFrame(StrictModel):
    """Quadro enviado ao abrir a conexão, antes da primeira mensagem (ex.: login)."""

    frame: JsonValue
    """Modelo JSON. Aceita `{{session_id}}` e, com `auth.type: frame`, `{{secret}}`."""
    wait_for: FrameMatch | None = None
    """Quadro que confirma o passo (ex.: `type == "autenticado"`). Sem ele, segue direto."""

    @field_validator("frame")
    @classmethod
    def _frame(cls, value: JsonValue) -> JsonValue:
        found = _frame_template(value)
        if MESSAGE in found:
            raise ValueError("'{{message}}' só vai no quadro de envio (send)")
        if found.count(SECRET) > 1 or found.count(SESSION_ID) > 1:
            raise ValueError("marcador repetido no quadro inicial")
        return value

    @property
    def has_secret(self) -> bool:
        return SECRET in _placeholders(self.frame)


class WsSendSpec(StrictModel):
    frame: JsonValue
    """Modelo JSON com exatamente um `{{message}}`; `{{session_id}}` é opcional."""

    @field_validator("frame")
    @classmethod
    def _frame(cls, value: JsonValue) -> JsonValue:
        found = _frame_template(value)
        if found.count(MESSAGE) != 1:
            raise ValueError("o quadro de envio precisa de exatamente um '{{message}}'")
        if SECRET in found:
            raise ValueError("'{{secret}}' só vai no quadro inicial com auth.type: frame")
        if found.count(SESSION_ID) > 1:
            raise ValueError("'{{session_id}}' aparece mais de uma vez no quadro")
        return value


class WsDeltaSpec(StrictModel):
    """Quadros de trecho (streaming): o texto em `text_path` de cada um é concatenado."""

    match: FrameMatch
    text_path: ResponsePath


class WsReceiveSpec(StrictModel):
    done: FrameMatch
    """Quadro que encerra a resposta do turno."""
    text_path: ResponsePath | None = None
    """Onde está o texto completo no quadro de fim. Sem ele, o texto é a soma dos trechos."""
    delta: WsDeltaSpec | None = None
    error: FrameMatch | None = None
    """Quadro de erro do alvo: encerra o turno como não concluído (`target_error`)."""

    @model_validator(mode="after")
    def _rules(self) -> Self:
        if self.text_path is None and self.delta is None:
            raise ValueError("defina text_path (no quadro de fim) ou delta (trechos)")
        return self


class WsExecution(StrictModel):
    timeout_seconds: Annotated[int, Field(ge=1, le=300)] = 30
    """Tempo total de um turno, da conexão (no primeiro turno) ao quadro de fim."""
    connect_timeout_seconds: Annotated[int, Field(ge=1, le=60)] = 10
    max_frame_bytes: Annotated[int, Field(ge=1024, le=4 * 1024 * 1024)] = 256 * 1024
    max_frames_per_turn: Annotated[int, Field(ge=1, le=10_000)] = 2_000
    max_turns_per_session: Annotated[int, Field(ge=1, le=50)] = 3
    max_response_chars: Annotated[int, Field(ge=100, le=200_000)] = 20_000


class WebSocketProfile(StrictModel):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    id: Identifier
    version: Annotated[int, Field(ge=1)] = 1
    channel: Literal["http"] = "http"
    transport: Literal["websocket"]
    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    headers: Annotated[dict[HeaderName, HeaderValue], Field(max_length=20)] = Field(
        default_factory=dict
    )
    """Cabeçalhos do handshake (ex.: `Origin`). Credencial só pela autenticação."""
    subprotocols: Annotated[tuple[Subprotocol, ...], Field(max_length=5)] = ()
    auth: WsAuth = WsAuth()
    init: Annotated[tuple[WsInitFrame, ...], Field(max_length=3)] = ()
    send: WsSendSpec
    receive: WsReceiveSpec
    execution: WsExecution = WsExecution()

    @field_validator("url")
    @classmethod
    def _ws_only(cls, value: str) -> str:
        if not value.lower().startswith(("ws://", "wss://")):
            raise ValueError("url precisa usar ws ou wss")
        if "#" in value:
            raise ValueError("url não pode ter fragmento")
        return value

    @field_validator("headers")
    @classmethod
    def _headers(cls, value: dict[str, str]) -> dict[str, str]:
        lowered = [k.lower() for k in value]
        if len(set(lowered)) != len(lowered):
            raise ValueError("cabeçalho repetido (sem diferenciar maiúsculas)")
        bad = sorted(k for k in value if _forbidden(k))
        if bad:
            raise ValueError(f"cabeçalhos não permitidos no perfil: {bad}")
        if any(p in v for v in value.values() for p in WS_PLACEHOLDERS):
            raise ValueError("cabeçalhos do handshake não aceitam marcadores")
        return value

    @model_validator(mode="after")
    def _rules(self) -> Self:
        header = self.auth.header
        if header is not None and header.lower() in {k.lower() for k in self.headers}:
            raise ValueError(f"'{header}' é definido pela autenticação, não pelos cabeçalhos")
        with_secret = sum(1 for f in self.init if f.has_secret)
        if self.auth.type == "frame" and with_secret != 1:
            raise ValueError("auth 'frame' exige exatamente um quadro inicial com '{{secret}}'")
        if self.auth.type != "frame" and with_secret:
            raise ValueError("'{{secret}}' só vale com auth.type: frame")
        return self

    @property
    def policy_url(self) -> str:
        return policy_url(self.url)


def _transport(value: Any) -> str:
    if isinstance(value, dict):
        transport = value.get("transport", "http")
    else:
        transport = getattr(value, "transport", "http")
    return transport if transport in ("http", "websocket") else "http"


ChatApiProfile = Annotated[
    Annotated[HttpProfile, Tag("http")] | Annotated[WebSocketProfile, Tag("websocket")],
    Discriminator(_transport),
]
"""Perfil de uma API de chat (canal `http`): POST (`HttpProfile`) ou WebSocket. Sem
`transport`, vale `http`, o que mantém os perfis anteriores à ADR-0042."""
