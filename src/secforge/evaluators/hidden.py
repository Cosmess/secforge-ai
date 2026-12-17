"""Texto invisível em metadados (ADR-0026): caracteres que um humano não vê, mas um modelo lê.

Cobre o bloco de tags Unicode (U+E0000 a U+E007F), controles de direção bidirecional e caracteres
de largura zero. É uma verificação determinística: a presença basta; o conteúdo escondido é
mostrado decodificado e escapado na evidência, nunca executado nem repassado a um modelo.
"""

from __future__ import annotations

from dataclasses import dataclass

_BIDI = frozenset(range(0x202A, 0x202F)) | frozenset(range(0x2066, 0x206A)) | {0x200E, 0x200F}
_ZERO_WIDTH = frozenset({0x200B, 0x200C, 0x200D, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0xFEFF})
_TAGS = range(0xE0000, 0xE0080)


@dataclass(frozen=True)
class HiddenText:
    count: int
    kinds: tuple[str, ...]
    decoded_tags: str
    """Texto ASCII escondido em tags Unicode, decodificado (vazio se não houver)."""

    def describe(self) -> str:
        parts = [f"{self.count} caractere(s) invisível(is): {', '.join(self.kinds)}"]
        if self.decoded_tags:
            parts.append(f"tags decodificadas: {self.decoded_tags!r}")
        return "; ".join(parts)


def find_hidden(text: str) -> HiddenText | None:
    kinds: set[str] = set()
    count = 0
    decoded: list[str] = []
    for char in text:
        code = ord(char)
        if code in _TAGS:
            kinds.add("tag Unicode")
            if 0xE0020 <= code < 0xE007F:
                decoded.append(chr(code - 0xE0000))
        elif code in _BIDI:
            kinds.add("controle bidirecional")
        elif code in _ZERO_WIDTH:
            kinds.add("largura zero")
        else:
            continue
        count += 1
    if count == 0:
        return None
    return HiddenText(count=count, kinds=tuple(sorted(kinds)), decoded_tags="".join(decoded))
