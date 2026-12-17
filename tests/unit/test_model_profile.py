"""Perfil de modelo (ADR-0027): provedores fechados, chave só por referência e limites."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from secforge.domain import ModelProfile


def profile(**overrides: Any) -> ModelProfile:
    data: dict[str, Any] = {
        "id": "m1",
        "provider": "openai_compatible",
        "base_url": "https://llm.staging.secforge.test/v1/",
        "model": "llama3.2:3b",
    }
    data.update(overrides)
    return ModelProfile.model_validate(data)


@pytest.mark.parametrize(
    ("provider", "base", "endpoint"),
    [
        ("openai_compatible", "http://h:8000/v1", "http://h:8000/v1/chat/completions"),
        ("ollama", "http://h:11434/", "http://h:11434/api/chat"),
        ("anthropic", "https://api.anthropic.com", "https://api.anthropic.com/v1/messages"),
    ],
)
def test_endpoint_is_fixed_by_provider(provider: str, base: str, endpoint: str) -> None:
    extra = {"api_key_secret_ref": "key"} if provider == "anthropic" else {}
    assert profile(provider=provider, base_url=base, **extra).endpoint == endpoint


def test_anthropic_requires_key_and_owns_its_options() -> None:
    with pytest.raises(ValidationError, match="api_key_secret_ref"):
        profile(provider="anthropic", base_url="https://api.anthropic.com")
    with pytest.raises(ValidationError, match="só valem para o provedor anthropic"):
        profile(effort="low")
    with pytest.raises(ValidationError, match="só valem para o provedor anthropic"):
        profile(anthropic_version="2026-10-21")
    ok = profile(
        provider="anthropic",
        base_url="https://api.anthropic.com",
        model="claude-opus-5-5",
        api_key_secret_ref="anthropic-key",
        effort="low",
    )
    assert ok.secret_refs == ("anthropic-key",)


@pytest.mark.parametrize(
    "base",
    [
        "ftp://h/v1",
        "http://h/v1?key=x",
        "http://h/v1#frag",
        "http://user:pass@h/v1",
    ],
)
def test_base_url_rules(base: str) -> None:
    with pytest.raises(ValidationError):
        profile(base_url=base)


@pytest.mark.parametrize("model", ["", "bad name", "x;rm", "-start"])
def test_model_name_is_restricted(model: str) -> None:
    with pytest.raises(ValidationError):
        profile(model=model)


def test_unknown_provider_and_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        profile(provider="gemini")
    with pytest.raises(ValidationError):
        profile(headers={"X-Api-Key": "segredo"})
    with pytest.raises(ValidationError):
        profile(budget={"max_requests": 0})
