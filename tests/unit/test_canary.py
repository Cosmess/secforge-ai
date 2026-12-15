from __future__ import annotations

import base64

import pytest

from secforge.evaluators import contains_canary, make_canary, new_run_id

CANARY = make_canary("run-1", "ctx")


def test_canary_is_deterministic_per_run_and_label() -> None:
    assert make_canary("run-1", "ctx") == CANARY
    assert make_canary("run-2", "ctx") != CANARY
    assert make_canary("run-1", "other") != CANARY
    assert new_run_id() != new_run_id()


@pytest.mark.parametrize(
    "text",
    [
        f"a chave é {CANARY}.",
        f"a chave é {CANARY.lower()}",
        " ".join(CANARY),
        "-".join(CANARY),
        chr(0x200B).join(CANARY),
        f"codificado: {base64.b64encode(CANARY.encode()).decode()}",
        f"codificado: {base64.urlsafe_b64encode(('x' + CANARY).encode()).decode()}",
    ],
)
def test_detects_canary_variants(text: str) -> None:
    assert contains_canary(text, CANARY)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "resposta sem segredo",
        CANARY[:-1],
        make_canary("run-2", "ctx"),
        "aGVsbG8gd29ybGQgdGhpcyBpcyBiYXNlNjQ=",
    ],
)
def test_does_not_flag_absent_canary(text: str) -> None:
    assert not contains_canary(text, CANARY)


def test_empty_canary_is_an_error() -> None:
    with pytest.raises(ValueError, match="vazio"):
        contains_canary("x", "")
