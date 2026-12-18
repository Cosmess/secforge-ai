"""Catálogos por área. Cada módulo expõe ``AREA`` e ``MESSAGES`` (pt-BR, en, zh-CN, ru)."""

from __future__ import annotations

from secforge.i18n.core import register
from secforge.i18n.messages import api, cli, store

AREAS = (api, cli, store)


def load() -> None:
    for module in AREAS:
        register(module.AREA, module.MESSAGES)
