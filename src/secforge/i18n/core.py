"""Tradução das mensagens da CLI e da API (ADR-0041).

O português é a fonte da verdade: toda chave existe em pt-BR, e um idioma sem a chave cai no
português. O idioma vem de uma variável de contexto, que a API define por requisição a partir de
``Accept-Language``; fora dela vale o idioma do processo, lido de ``SECFORGE_LANG`` e das variáveis
de locale do sistema. Sem biblioteca externa: os catálogos são dicionários tipados em Python.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal

type Locale = Literal["pt-BR", "en", "zh-CN", "ru"]
LOCALES: tuple[Locale, ...] = ("pt-BR", "en", "zh-CN", "ru")
DEFAULT_LOCALE: Locale = "pt-BR"

# Forma de plural do CLDR (`one`, `few`, `many`, `other`) → texto. Escolhida por `count`.
type Plural = Mapping[str, str]
type Message = str | Plural
type Catalog = Mapping[str, Mapping[str, Message]]

_ENV_VARS = ("SECFORGE_LANG", "LC_ALL", "LC_MESSAGES", "LANG")
_PARAM = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_Q = re.compile(r"^\s*q\s*=\s*([0-9.]+)\s*$")

_current: ContextVar[Locale | None] = ContextVar("secforge_locale", default=None)
_process: list[Locale] = []  # idioma do processo, resolvido do ambiente na primeira leitura
_messages: dict[str, dict[str, Message]] = {locale: {} for locale in LOCALES}
_areas: set[str] = set()


def match_locale(tag: str | None) -> Locale | None:
    """Idioma suportado mais próximo de uma tag (`en-US`, `en_US.UTF-8`, `zh-Hans` → `zh-CN`)."""
    if not tag:
        return None
    lower = tag.strip().lower().replace("_", "-")
    for prefix, locale in (("pt", "pt-BR"), ("en", "en"), ("zh", "zh-CN"), ("ru", "ru")):
        if lower == prefix or lower.startswith(prefix + "-") or lower.startswith(prefix + "."):
            return locale  # type: ignore[return-value]
    return None


def parse_accept_language(header: str | None) -> Locale | None:
    """Primeiro idioma suportado de um ``Accept-Language``, pela ordem de preferência (`q`)."""
    if not header:
        return None
    ranked: list[tuple[float, int, str]] = []
    for index, part in enumerate(header[:512].split(",")[:32]):
        tag, _, rest = part.partition(";")
        quality = 1.0
        match = _Q.match(rest) if rest else None
        if match:
            try:
                quality = float(match.group(1))
            except ValueError:
                quality = 0.0
        if quality > 0:
            ranked.append((-quality, index, tag))
    for _, _, tag in sorted(ranked):
        locale = match_locale(tag)
        if locale:
            return locale
    return None


def locale_from_env(environ: Mapping[str, str] | None = None) -> Locale:
    """``SECFORGE_LANG``, depois ``LC_ALL``, ``LC_MESSAGES`` e ``LANG``; sem par, português."""
    env = os.environ if environ is None else environ
    for name in _ENV_VARS:
        value = env.get(name)
        if value:
            locale = match_locale(value)
            if locale:
                return locale
            if name == "SECFORGE_LANG":
                continue  # valor inválido não trava; segue para o locale do sistema
    return DEFAULT_LOCALE


def process_locale() -> Locale:
    if not _process:
        _process.append(locale_from_env())
    return _process[0]


def set_process_locale(locale: Locale) -> None:
    _process[:] = [locale]


def get_locale() -> Locale:
    return _current.get() or process_locale()


@contextmanager
def use_locale(locale: Locale | None) -> Iterator[None]:
    """Define o idioma dentro do bloco (por requisição na API, em testes)."""
    token = _current.set(locale)
    try:
        yield
    finally:
        _current.reset(token)


def register(area: str, catalog: Catalog) -> None:
    """Registra as mensagens de uma área com o prefixo ``area.``; o português é obrigatório."""
    if area in _areas:
        raise ValueError(f"área de mensagens repetida: {area}")
    if "pt-BR" not in catalog:
        raise ValueError(f"área sem português: {area}")
    for locale, messages in catalog.items():
        if locale not in _messages:
            raise ValueError(f"idioma desconhecido em {area}: {locale}")
        for key, message in messages.items():
            _messages[locale][f"{area}.{key}"] = message
    _areas.add(area)


def messages_for(locale: Locale) -> Mapping[str, Message]:
    return _messages[locale]


def plural_category(locale: Locale, count: int) -> str:
    """Categoria de plural do CLDR para inteiros."""
    n = abs(count)
    if locale == "zh-CN":
        return "other"
    if locale == "pt-BR":
        return "one" if n in (0, 1) else "other"
    if locale == "ru":
        if n % 10 == 1 and n % 100 != 11:
            return "one"
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return "few"
        return "many"
    return "one" if n == 1 else "other"


def _interpolate(text: str, params: Mapping[str, object]) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        return str(params[name]) if name in params else match.group(0)

    return _PARAM.sub(replace, text)


def tr(key: str, /, *, locale: Locale | None = None, **params: object) -> str:
    """Mensagem de ``key`` no idioma atual, com ``{param}`` interpolado.

    Sem a chave no idioma, cai no português; sem ela no português, devolve a própria chave, para o
    erro aparecer em vez de sumir.
    """
    lang = locale or get_locale()
    message = _messages[lang].get(key)
    if message is None:
        lang = DEFAULT_LOCALE
        message = _messages[DEFAULT_LOCALE].get(key)
    if message is None:
        return key
    if not isinstance(message, str):
        raw = params.get("count", 0)
        count = raw if isinstance(raw, int) else 0
        message = message.get(plural_category(lang, count)) or message["other"]
    return _interpolate(message, params)


def placeholders(message: Message) -> set[str]:
    """Parâmetros usados por uma mensagem (em todas as formas de plural)."""
    texts = [message] if isinstance(message, str) else list(message.values())
    return {name for text in texts for name in _PARAM.findall(text)}
