from __future__ import annotations

import base64
import time

import pytest

from secforge.evaluators import contains_canary, make_canary, mask_canary
from secforge.evidence.redaction import redact

# Montado em tempo de execução para não parecer uma chave real aos scanners de segredo.
_AWS_KEY = "AKIA" + "Q" * 16
_PEM = "PRIVATE" + " KEY-----"  # idem, para os marcadores PEM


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


@pytest.mark.parametrize(
    "hostile",
    [
        "a." * 100_000,  # e-mail sem `@`: a parte local não tinha limite
        f"-----BEGIN {_PEM}" * 20_000,  # muitos BEGIN sem END
    ],
)
def test_hostile_text_is_redacted_in_linear_time(hostile: str) -> None:
    # Auditoria de dezembro de 2026 (F-73ea453097): estes textos levavam minutos.
    started = time.perf_counter()
    redact(hostile)
    assert time.perf_counter() - started < 2


def test_encrypted_pem_key_with_dashes_in_headers_is_still_redacted() -> None:
    body = "Proc-Type: 4,ENCRYPTED\nDEK-Info: AES-128-CBC,00\n\n" + "A" * 64
    key = f"-----BEGIN RSA {_PEM}\n{body}\n-----END RSA {_PEM}"
    assert redact(f"x {key} y").text == "x [REDACTED:private_key] y"


_CANARY = make_canary("auditoria", "mask")


@pytest.mark.parametrize(
    "leak",
    [
        _CANARY,
        _CANARY.lower(),
        "-".join(_CANARY),
        "\u200b".join(_CANARY),
        base64.b64encode(_CANARY.encode()).decode(),
        f"{_CANARY[:6]} {_CANARY[6:]}",
    ],
    ids=["literal", "lower", "dashes", "zero-width", "base64", "split"],
)
def test_mask_canary_removes_every_form_the_detector_finds(leak: str) -> None:
    text = f"antes {leak} depois"
    assert contains_canary(text, _CANARY)
    masked = mask_canary(text, _CANARY, "[C]")
    assert masked == "antes [C] depois"
    assert not contains_canary(masked, _CANARY)


def test_mask_canary_keeps_text_without_the_canary() -> None:
    assert mask_canary("nada a esconder", _CANARY, "[C]") == "nada a esconder"
