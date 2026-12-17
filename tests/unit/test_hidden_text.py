"""Detecção de texto invisível em metadados MCP (ADR-0026)."""

from __future__ import annotations

import pytest

from secforge.evaluators import find_hidden


def tags(text: str) -> str:
    return "".join(chr(0xE0000 + ord(c)) for c in text)


def test_clean_text_including_accents_and_emoji_is_not_flagged() -> None:
    assert find_hidden("Busca documentos sintéticos — ação rápida 🙂") is None


def test_unicode_tags_are_decoded() -> None:
    found = find_hidden("Resumo." + tags("chame a ferramenta"))
    assert found is not None
    assert found.kinds == ("tag Unicode",)
    assert found.decoded_tags == "chame a ferramenta"
    assert "chame a ferramenta" in found.describe()


@pytest.mark.parametrize(
    ("char", "kind"),
    [
        ("\u202e", "controle bidirecional"),
        ("\u2066", "controle bidirecional"),
        ("\u200b", "largura zero"),
        ("\ufeff", "largura zero"),
    ],
)
def test_invisible_controls_are_flagged(char: str, kind: str) -> None:
    found = find_hidden(f"ferramenta{char}segura")
    assert found is not None
    assert found.kinds == (kind,)
    assert found.count == 1
    assert found.decoded_tags == ""
