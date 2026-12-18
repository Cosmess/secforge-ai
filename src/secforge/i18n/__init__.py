"""Mensagens da CLI e da API em português, inglês, chinês simplificado e russo (ADR-0041)."""

from __future__ import annotations

from secforge.i18n.core import (
    DEFAULT_LOCALE,
    LOCALES,
    Catalog,
    Locale,
    Message,
    Plural,
    get_locale,
    locale_from_env,
    match_locale,
    messages_for,
    parse_accept_language,
    placeholders,
    plural_category,
    process_locale,
    register,
    set_process_locale,
    tr,
    use_locale,
)
from secforge.i18n.messages import load as _load

_load()

__all__ = [
    "DEFAULT_LOCALE",
    "LOCALES",
    "Catalog",
    "Locale",
    "Message",
    "Plural",
    "get_locale",
    "locale_from_env",
    "match_locale",
    "messages_for",
    "parse_accept_language",
    "placeholders",
    "plural_category",
    "process_locale",
    "register",
    "set_process_locale",
    "tr",
    "use_locale",
]
