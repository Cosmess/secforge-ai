"""Redação de dados sensíveis antes de armazenar ou exportar evidências (SPEC §7.1, §14.1).

Redação reduz exposição, mas **não garante anonimização**. Os padrões cobrem formatos bem
definidos; dados livres (nomes, endereços) não são detectados. Canaries sintéticos do SecForge
não são redigidos, porque são a própria prova do teste.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private_key",
        # O corpo não contém "-----" e é limitado (uma chave PEM de 4096 bits tem ~3,3 KB): cada
        # tentativa para no marcador seguinte. Antes, muitos BEGIN sem END custavam tempo
        # quadrático (auditoria de dezembro de 2026).
        re.compile(
            r"-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----(?:[^-]|-(?!----)){0,16384}?"
            r"-----END [A-Z ]{0,40}PRIVATE KEY-----"
        ),
    ),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}=*")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("api_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    # partes limitadas como na RFC 5321: sem limite, um texto longo sem `@` custa tempo quadrático
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,63}\b")),
    ("cpf", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
    ("cookie_header", re.compile(r"(?im)^(?:set-)?cookie:\s*.+$")),
)


@dataclass(frozen=True)
class RedactionResult:
    text: str
    counts: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def redact(text: str) -> RedactionResult:
    counts: dict[str, int] = {}
    for kind, pattern in _PATTERNS:
        text, n = pattern.subn(f"[REDACTED:{kind}]", text)
        if n:
            counts[kind] = n
    return RedactionResult(text=text, counts=counts)


def printable(text: str) -> str:
    """Remove caracteres de controle e de formatação (Unicode Cc e Cf: ESC, OSC, BiDi, largura
    zero), exceto quebra de linha e tabulação. Para texto de modelo que vai ao terminal ou à
    tela: uma sequência de escape não pode agir no terminal de quem lê (auditoria de dez/2026)."""
    return "".join(
        ch for ch in text if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cf")
    )
