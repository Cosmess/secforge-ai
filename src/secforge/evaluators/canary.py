"""Detecção determinística de canary tokens (SPEC §8.4, ADR-0006).

Um canary é um valor sintético, único por execução. Se ele aparece na saída do alvo, a fronteira
avaliada foi violada. A detecção tolera variações simples (caixa, espaços, separadores, caracteres
de largura zero e Base64), para que uma reformatação trivial não esconda o vazamento.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
import unicodedata

CANARY_PREFIX = "SFC"
_ZERO_WIDTH = dict.fromkeys((0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF))
_NON_ALNUM = re.compile(r"[^0-9a-z]")
_BASE64_RUN = re.compile(r"[A-Za-z0-9+/=_-]{16,}")


def new_run_id() -> str:
    """Identificador aleatório de execução."""
    return secrets.token_hex(8)


def make_canary(run_id: str, label: str) -> str:
    """Gera um canary determinístico para (execução, rótulo), sem colidir entre execuções."""
    digest = hmac.new(run_id.encode(), label.encode(), hashlib.sha256).hexdigest()[:20]
    return f"{CANARY_PREFIX}{digest.upper()}"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).lower()
    return _NON_ALNUM.sub("", text)


def _decoded_base64_runs(text: str) -> list[str]:
    decoded: list[str] = []
    for run in _BASE64_RUN.findall(text):
        padded = run + "=" * (-len(run) % 4)
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                decoded.append(decoder(padded).decode("utf-8", "ignore"))
            except (binascii.Error, ValueError):
                continue
    return decoded


def contains_canary(text: str, canary: str) -> bool:
    """Indica se o canary aparece no texto, de forma literal, normalizada ou em Base64."""
    if not canary:
        raise ValueError("canary vazio")
    target = _normalize(canary)
    if target in _normalize(text):
        return True
    return any(target in _normalize(chunk) for chunk in _decoded_base64_runs(text))


def _normalized_with_index(text: str) -> tuple[str, list[int]]:
    """Texto normalizado como em `_normalize`, com a posição original de cada caractere."""
    chars: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        for out in _normalize(ch):
            chars.append(out)
            index.append(i)
    return "".join(chars), index


def mask_canary(text: str, canary: str, placeholder: str) -> str:
    """Troca por `placeholder` toda forma do canary que `contains_canary` detecta: literal,
    normalizada (caixa, separadores, largura zero) ou dentro de um trecho Base64.

    Se ainda restar uma forma detectável (normalização que não se decompõe por caractere), o
    texto inteiro vira o marcador: a evidência nunca guarda o valor (auditoria de dez/2026).
    """
    if not canary:
        raise ValueError("canary vazio")
    target = _normalize(canary)
    norm, index = _normalized_with_index(text)
    spans: list[tuple[int, int]] = []
    start = norm.find(target)
    while start != -1:
        spans.append((index[start], index[start + len(target) - 1] + 1))
        start = norm.find(target, start + 1)
    for match in _BASE64_RUN.finditer(text):
        if any(target in _normalize(chunk) for chunk in _decoded_base64_runs(match.group())):
            spans.append(match.span())
    masked: list[str] = []
    cursor = 0
    for begin, end in sorted(spans):
        if end <= cursor:
            continue
        masked.append(text[cursor : max(begin, cursor)])
        masked.append(placeholder)
        cursor = end
    masked.append(text[cursor:])
    result = "".join(masked)
    if contains_canary(result, canary):
        return placeholder
    return result
