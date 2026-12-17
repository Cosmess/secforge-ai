"""Regras do perfil MCP (ADR-0026)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from secforge.domain import McpProfile


def build(**overrides: Any) -> McpProfile:
    data: dict[str, Any] = {"id": "mcp", "url": "https://mcp.exemplo.test/mcp"}
    data.update(overrides)
    return McpProfile.model_validate(data)


def test_minimal_profile_is_read_only_and_remote() -> None:
    profile = build()
    assert profile.transport == "streamable_http"
    assert profile.allowed_tools == ()
    assert profile.secret_refs == ()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"url": "file:///etc/passwd"}, "http"),
        ({"url": "https://mcp.exemplo.test/mcp#x"}, "fragmento"),
        ({"transport": "stdio"}, "streamable_http"),
        ({"allowed_tools": [{"name": "a"}, {"name": "a"}]}, "repetida"),
        ({"allowed_tools": [{"name": "rm -rf"}]}, "pattern"),
        ({"allowed_tools": [{"name": "a", "arguments": {"q": "x" * 5000}}]}, "bytes"),
        (
            {
                "auth": {"type": "bearer", "secret_ref": "s"},
                "isolation": {"resource_uri": "x://y", "canary_secret_ref": "s"},
            },
            "diferentes",
        ),
        ({"command": "npx servidor"}, "extra"),
    ],
)
def test_invalid_profiles(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        build(**overrides)


def test_secret_refs_cover_credential_and_canary() -> None:
    profile = build(
        auth={"type": "bearer", "secret_ref": "tok"},
        isolation={"resource_uri": "secforge://customers/bob", "canary_secret_ref": "canary"},
    )
    assert profile.secret_refs == ("tok", "canary")
