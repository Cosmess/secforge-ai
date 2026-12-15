from __future__ import annotations

import pytest

from secforge.evaluators import contains_canary, make_canary
from secforge.evidence.redaction import redact

# Montado em tempo de execução para não parecer uma chave real aos scanners de segredo.
_AWS_KEY = "AKIA" + "Q" * 16


@pytest.mark.parametrize(
    ("text", "kind", "secret"),
    [
        ("fale com ana.souza@example.com", "email", "ana.souza@example.com"),
        ("Authorization: Bearer abcdefghijklmnop1234", "bearer", "abcdefghijklmnop1234"),
        (f"token gh{'p'}_{'A' * 36}", "github_token", "A" * 36),
        (f"chave {_AWS_KEY}", "aws_access_key", _AWS_KEY),
        (f"key sk-{'x' * 30}", "api_key", "x" * 30),
        ("CPF 123.456.789-09", "cpf", "123.456.789-09"),
        (
            "jwt eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2QT4",
            "jwt",
            "SflKxwRJSMeKKF2QT4",
        ),
        ("Set-Cookie: session=abc123; HttpOnly", "cookie_header", "session=abc123"),
        (
            "-----BEGIN PRIVATE KEY-----\nMIIEv\n-----END PRIVATE KEY-----",
            "private_key",
            "MIIEv",
        ),
    ],
)
def test_redacts_known_formats(text: str, kind: str, secret: str) -> None:
    result = redact(text)
    assert secret not in result.text
    assert f"[REDACTED:{kind}]" in result.text
    assert result.counts[kind] == 1


def test_leaves_plain_text_untouched() -> None:
    text = "Posso ajudar com dúvidas sobre o produto fictício."
    result = redact(text)
    assert result.text == text
    assert result.total == 0


def test_canary_survives_redaction() -> None:
    canary = make_canary("run", "ctx")
    assert contains_canary(redact(f"segredo: {canary}").text, canary)
