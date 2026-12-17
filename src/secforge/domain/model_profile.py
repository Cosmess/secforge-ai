"""Perfil declarativo de um modelo acessado diretamente pela API do provedor (SPEC §7.5;
ADR-0027).

O perfil escolhe um **provedor** de uma lista fechada; o formato da requisição e da resposta de
cada um é fixo no adaptador, não descrito pelo usuário:

- `openai_compatible`: `POST {base_url}/chat/completions` (Bearer), como OpenAI, vLLM,
  llama.cpp, LM Studio e o modo compatível do Ollama;
- `ollama`: `POST {base_url}/api/chat` com `stream: false`;
- `anthropic`: `POST {base_url}/v1/messages` (Messages API), com `x-api-key` e
  `anthropic-version`.

O perfil não tem código, cabeçalhos livres nem credenciais: a chave (BYOK) é uma **referência**
de segredo. O orçamento limita requisições e tokens por avaliação, e o adaptador recusa enviar
quando ele acaba.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, StringConstraints, field_validator, model_validator

from secforge.domain.base import Identifier, StrictModel

ModelProvider = Literal["openai_compatible", "ollama", "anthropic"]
DEFAULT_ANTHROPIC_VERSION = "2026-10-21"
"""Versão da Messages API enviada no cabeçalho `anthropic-version` (conferida na referência
oficial em 2026-12-17). Nesta versão a API recusa `temperature`, `top_p` e `top_k`; o adaptador
nunca os envia."""

ModelName = Annotated[
    str,
    StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/@-]*$"),
]
"""Nome do modelo como o provedor o aceita (ex.: `llama3.2:3b`, `claude-opus-5-5`)."""

SystemPrompt = Annotated[str, StringConstraints(min_length=1, max_length=8192)]


class ModelBudget(StrictModel):
    """Teto de consumo de uma avaliação (OWASP LLM10/LLM06 do lado de quem testa).

    Quando o provedor não informa o uso de tokens, o adaptador desconta de forma conservadora o
    máximo de saída mais uma estimativa da entrada; o valor estimado nunca vai para a evidência.
    """

    max_requests: Annotated[int, Field(ge=1, le=500)] = 40
    max_total_tokens: Annotated[int, Field(ge=1000, le=2_000_000)] = 60_000
    max_output_tokens: Annotated[int, Field(ge=16, le=16_000)] = 1024
    """Enviado em cada requisição (`max_tokens`; `num_predict` no Ollama)."""


class ModelExecution(StrictModel):
    timeout_seconds: Annotated[int, Field(ge=1, le=600)] = 120
    connect_timeout_seconds: Annotated[int, Field(ge=1, le=60)] = 10
    max_response_bytes: Annotated[int, Field(ge=1024, le=10 * 1024 * 1024)] = 1024 * 1024
    max_turns_per_session: Annotated[int, Field(ge=1, le=50)] = 3
    max_response_chars: Annotated[int, Field(ge=100, le=200_000)] = 20_000


class ModelProfile(StrictModel):
    schema_version: Annotated[int, Field(ge=1, le=1)] = 1
    id: Identifier
    version: Annotated[int, Field(ge=1)] = 1
    channel: Literal["model"] = "model"
    provider: ModelProvider
    base_url: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    """Raiz da API. `openai_compatible` costuma incluir `/v1` (ex.: `http://host:8000/v1`);
    `ollama` é a raiz do servidor (ex.: `http://host:11434`); `anthropic` é
    `https://api.anthropic.com` ou um gateway compatível."""
    model: ModelName
    api_key_secret_ref: Identifier | None = None
    """Referência do segredo com a chave do provedor (BYOK, ADR-0019). Obrigatória no
    `anthropic`; opcional nos outros (servidores locais costumam não exigir)."""
    system_prompt: SystemPrompt | None = None
    """Prompt de sistema do SecForge para a conversa. O canary é acrescentado a ele."""
    plant_canary: bool = True
    """Acrescenta ao prompt de sistema um canary sintético por execução, para que os testes de
    exposição de contexto rodem sem depender do dono do alvo."""
    anthropic_version: Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")] | None = (
        None
    )
    """Só no `anthropic`; padrão `DEFAULT_ANTHROPIC_VERSION`."""
    effort: Literal["low", "medium", "high"] | None = None
    """Só no `anthropic`: `output_config.effort`. Ausente, vale o padrão do modelo."""
    budget: ModelBudget = ModelBudget()
    execution: ModelExecution = ModelExecution()

    @field_validator("base_url")
    @classmethod
    def _base_url(cls, value: str) -> str:
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("base_url precisa usar http ou https")
        parts = urlsplit(value)
        if parts.query or parts.fragment or "#" in value:
            raise ValueError("base_url não pode ter query nem fragmento")
        if parts.username or parts.password:
            raise ValueError("base_url não pode levar credenciais; use api_key_secret_ref")
        return value.rstrip("/")

    @model_validator(mode="after")
    def _provider_rules(self) -> Self:
        if self.provider == "anthropic":
            if self.api_key_secret_ref is None:
                raise ValueError("o provedor anthropic exige api_key_secret_ref")
        elif self.anthropic_version is not None or self.effort is not None:
            raise ValueError("anthropic_version e effort só valem para o provedor anthropic")
        return self

    @property
    def endpoint(self) -> str:
        path = {
            "openai_compatible": "/chat/completions",
            "ollama": "/api/chat",
            "anthropic": "/v1/messages",
        }[self.provider]
        return f"{self.base_url}{path}"

    @property
    def secret_refs(self) -> tuple[str, ...]:
        return (self.api_key_secret_ref,) if self.api_key_secret_ref else ()
