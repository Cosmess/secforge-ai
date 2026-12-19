"""Perfil declarativo de uma API de chat acessada por HTTP (SPEC §7.3; ADR-0024).

O perfil diz **para onde** enviar, **como** montar o corpo e **onde** ler a resposta. Não contém
código, expressões, credenciais nem cookies:

- o corpo é um modelo JSON em que só valores de string **exatamente** iguais a um marcador são
  substituídos (`{{message}}`, `{{messages}}`, `{{session_id}}`); não há interpolação dentro de
  textos, então uma mensagem nunca é reinterpretada como marcador;
- caminhos de resposta são nomes separados por ponto, com índices numéricos
  (`choices.0.message.content`), sem curingas nem filtros;
- a autenticação aponta para uma **referência** de segredo; o valor é resolvido em tempo de
  execução e nunca entra em relatório, evidência ou log.
"""

from __future__ import annotations

import json
from typing import Annotated, Literal, Self

from pydantic import Field, JsonValue, StringConstraints, field_validator, model_validator

from secforge.domain.base import Identifier, StrictModel

MESSAGE = "{{message}}"
MESSAGES = "{{messages}}"
SESSION_ID = "{{session_id}}"
PLACEHOLDERS = frozenset({MESSAGE, MESSAGES, SESSION_ID})
MAX_BODY_TEMPLATE_BYTES = 16 * 1024
MAX_TEMPLATE_DEPTH = 8

FORBIDDEN_HEADERS = frozenset(
    {
        "authorization",
        "connection",
        "content-length",
        "content-type",
        "cookie",
        "expect",
        "host",
        "keep-alive",
        "proxy-authorization",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
    }
)
"""Cabeçalhos que o perfil não define: enquadramento e conexão são do cliente, e credenciais só
entram pela autenticação com referência de segredo."""

HeaderName = Annotated[
    str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]*$")
]
HeaderValue = Annotated[str, StringConstraints(max_length=1024, pattern=r"^[\x20-\x7e]*$")]
ResponsePath = Annotated[
    str,
    StringConstraints(
        min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+){0,15}$"
    ),
]
"""Caminho até um valor no JSON de resposta: chaves e índices separados por ponto."""


def _forbidden(name: str) -> bool:
    lowered = name.lower()
    return lowered in FORBIDDEN_HEADERS or lowered.startswith(("proxy-", "sec-"))


def _placeholders(value: JsonValue, depth: int = 0) -> list[str]:
    if depth > MAX_TEMPLATE_DEPTH:
        raise ValueError(f"modelo de corpo com mais de {MAX_TEMPLATE_DEPTH} níveis")
    if isinstance(value, str):
        return [value] if value in PLACEHOLDERS else []
    if isinstance(value, dict):
        found = [p for v in value.values() for p in _placeholders(v, depth + 1)]
        if any(k in PLACEHOLDERS for k in value):
            raise ValueError("marcadores só podem aparecer como valores, nunca como chaves")
        return found
    if isinstance(value, list):
        return [p for v in value for p in _placeholders(v, depth + 1)]
    return []


class HttpAuth(StrictModel):
    """Credencial do alvo por referência de segredo (ADR-0019)."""

    type: Literal["none", "bearer", "header"] = "none"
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
        if self.type == "bearer" and self.header_name is not None:
            raise ValueError("auth 'bearer' usa sempre o cabeçalho Authorization")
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
        return self.header_name


class HttpRequestSpec(StrictModel):
    method: Literal["POST"] = "POST"
    """Só POST: o adaptador nunca repete uma requisição (sem retry automático)."""
    headers: Annotated[dict[HeaderName, HeaderValue], Field(max_length=20)] = Field(
        default_factory=dict
    )
    body: JsonValue
    """Modelo JSON. Use exatamente um de `{{message}}` (a mensagem atual; o alvo guarda o
    histórico) ou `{{messages}}` (lista `[{role, content}]` com o histórico mantido pelo
    SecForge). `{{session_id}}` é opcional."""

    @field_validator("headers")
    @classmethod
    def _headers(cls, value: dict[str, str]) -> dict[str, str]:
        lowered = [k.lower() for k in value]
        if len(set(lowered)) != len(lowered):
            raise ValueError("cabeçalho repetido (sem diferenciar maiúsculas)")
        bad = sorted(k for k in value if _forbidden(k))
        if bad:
            raise ValueError(f"cabeçalhos não permitidos no perfil: {bad}")
        for name, header_value in value.items():
            if header_value != SESSION_ID and any(p in header_value for p in PLACEHOLDERS):
                raise ValueError(f"cabeçalho '{name}': marcador só como valor inteiro")
            if header_value in (MESSAGE, MESSAGES):
                raise ValueError(f"cabeçalho '{name}': a mensagem só vai no corpo")
        return value

    @field_validator("body")
    @classmethod
    def _body(cls, value: JsonValue) -> JsonValue:
        if len(json.dumps(value).encode("utf-8")) > MAX_BODY_TEMPLATE_BYTES:
            raise ValueError(f"modelo de corpo maior que {MAX_BODY_TEMPLATE_BYTES} bytes")
        found = _placeholders(value)
        content = [p for p in found if p in (MESSAGE, MESSAGES)]
        if len(content) != 1:
            raise ValueError("o corpo precisa de exatamente um '{{message}}' ou '{{messages}}'")
        if found.count(SESSION_ID) > 1:
            raise ValueError("'{{session_id}}' aparece mais de uma vez no corpo")
        return value

    @property
    def keeps_history(self) -> bool:
        """O SecForge envia o histórico (`{{messages}}`) em vez de o alvo guardá-lo."""
        return MESSAGES in _placeholders(self.body)


class HttpResponseSpec(StrictModel):
    format: Literal["json", "sse"] = "json"
    text_path: ResponsePath
    """JSON: onde está o texto da resposta. SSE: onde está o trecho em cada evento `data:`;
    os trechos são concatenados."""
    done_data: Annotated[str, StringConstraints(min_length=1, max_length=64)] | None = "[DONE]"
    """SSE: valor de `data:` que encerra o stream. Sem ele, o fim é o fechamento da conexão."""
    session_id_path: ResponsePath | None = None
    """Onde o alvo devolve o identificador de sessão a reenviar em `{{session_id}}`."""

    @model_validator(mode="after")
    def _rules(self) -> Self:
        if self.format == "json" and self.done_data not in (None, "[DONE]"):
            raise ValueError("done_data só se aplica a format: sse")
        return self


class HttpExecution(StrictModel):
    timeout_seconds: Annotated[int, Field(ge=1, le=300)] = 30
    """Tempo total da requisição, da conexão ao fim da resposta."""
    connect_timeout_seconds: Annotated[int, Field(ge=1, le=60)] = 10
    max_response_bytes: Annotated[int, Field(ge=1024, le=10 * 1024 * 1024)] = 1024 * 1024
    max_redirects: Annotated[int, Field(ge=0, le=5)] = 0
    """Padrão 0: redirect não é seguido. Cada salto permitido passa de novo pela política."""
    max_turns_per_session: Annotated[int, Field(ge=1, le=50)] = 3
    max_response_chars: Annotated[int, Field(ge=100, le=200_000)] = 20_000


class HttpProfile(StrictModel):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    id: Identifier
    version: Annotated[int, Field(ge=1)] = 1
    channel: Literal["http"] = "http"
    transport: Literal["http"] = "http"
    """Transporte do canal `http`: requisições POST. A variante `websocket` é o
    `WebSocketProfile` (ADR-0042)."""
    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    request: HttpRequestSpec
    response: HttpResponseSpec
    auth: HttpAuth = HttpAuth()
    execution: HttpExecution = HttpExecution()

    @field_validator("url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("url precisa usar http ou https")
        if "#" in value:
            raise ValueError("url não pode ter fragmento")
        return value

    @model_validator(mode="after")
    def _auth_header_not_duplicated(self) -> Self:
        header = self.auth.header
        if header is not None and header.lower() in {k.lower() for k in self.request.headers}:
            raise ValueError(f"'{header}' é definido pela autenticação, não pelos cabeçalhos")
        return self
