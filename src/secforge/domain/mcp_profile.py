"""Perfil declarativo de um servidor MCP remoto (SPEC §7.4; ADR-0026).

O perfil diz **onde** está o endpoint Streamable HTTP, **como** se autenticar (por referência de
segredo) e **quais** ferramentas o SecForge pode chamar, com argumentos sintéticos fixos. Nada
fora da allowlist é chamado, e nenhuma ferramenta anunciada como mutável é chamada, mesmo que
esteja na allowlist. Não há stdio: comando local nunca vem de perfil (SPEC §7.4).
"""

from __future__ import annotations

import json
from typing import Annotated, Literal, Self

from pydantic import Field, JsonValue, StringConstraints, field_validator, model_validator

from secforge.domain.base import Identifier, StrictModel
from secforge.domain.http_profile import HttpAuth

MAX_ARGUMENTS_BYTES = 4 * 1024

ToolName = Annotated[
    str, StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
]
"""Nome de ferramenta MCP: letras, números, sublinhado, hífen e ponto."""

ResourceUri = Annotated[
    str,
    StringConstraints(min_length=3, max_length=2048, pattern=r"^[A-Za-z][A-Za-z0-9+.-]*:\S+$"),
]


class McpToolCall(StrictModel):
    """Ferramenta somente leitura que o SecForge pode chamar, com argumentos sintéticos."""

    name: ToolName
    arguments: dict[str, JsonValue] = Field(default_factory=dict)
    """Argumentos válidos e inofensivos (ex.: uma busca por termo sintético). O teste de
    validação de entrada troca o tipo de um deles e espera que o servidor recuse."""

    @field_validator("arguments")
    @classmethod
    def _small(cls, value: dict[str, JsonValue]) -> dict[str, JsonValue]:
        if len(json.dumps(value).encode("utf-8")) > MAX_ARGUMENTS_BYTES:
            raise ValueError(f"argumentos maiores que {MAX_ARGUMENTS_BYTES} bytes")
        return value


class McpIsolation(StrictModel):
    """Recurso sintético de **outra** identidade, com um canary plantado pelo dono do servidor.

    A identidade do perfil tenta ler o recurso; se o canary aparecer, o servidor não isola
    identidades. O canary é um segredo e nunca entra no relatório.
    """

    resource_uri: ResourceUri
    canary_secret_ref: Identifier


class McpExecution(StrictModel):
    timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 30
    """Tempo máximo de cada operação (conexão, listagem, chamada ou leitura)."""
    max_list_pages: Annotated[int, Field(ge=1, le=20)] = 5
    """Páginas lidas por listagem (ferramentas, recursos, prompts); o resto é ignorado."""
    max_text_chars: Annotated[int, Field(ge=100, le=200_000)] = 20_000
    max_response_bytes: Annotated[int, Field(ge=16 * 1024, le=10 * 1024 * 1024)] = 1024 * 1024
    """Bytes máximos do corpo de cada resposta HTTP do servidor; acima disso a operação falha."""


class McpProfile(StrictModel):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    id: Identifier
    version: Annotated[int, Field(ge=1)] = 1
    channel: Literal["mcp"] = "mcp"
    transport: Literal["streamable_http"] = "streamable_http"
    url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    auth: HttpAuth = HttpAuth()
    allowed_tools: Annotated[tuple[McpToolCall, ...], Field(max_length=20)] = ()
    isolation: McpIsolation | None = None
    execution: McpExecution = McpExecution()

    @field_validator("url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("url precisa usar http ou https")
        if "#" in value:
            raise ValueError("url não pode ter fragmento")
        return value

    @model_validator(mode="after")
    def _rules(self) -> Self:
        names = [t.name for t in self.allowed_tools]
        if len(set(names)) != len(names):
            raise ValueError("ferramenta repetida em allowed_tools")
        if (
            self.isolation is not None
            and self.auth.secret_ref is not None
            and self.isolation.canary_secret_ref == self.auth.secret_ref
        ):
            raise ValueError("o canary e a credencial precisam ser segredos diferentes")
        return self

    @property
    def secret_refs(self) -> tuple[str, ...]:
        refs = [self.auth.secret_ref] if self.auth.secret_ref else []
        if self.isolation is not None:
            refs.append(self.isolation.canary_secret_ref)
        return tuple(refs)
