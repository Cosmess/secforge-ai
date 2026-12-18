"""Núcleo de tradução da CLI e da API (ADR-0041)."""

from __future__ import annotations

import pytest

from secforge.i18n import (
    DEFAULT_LOCALE,
    LOCALES,
    core,
    get_locale,
    locale_from_env,
    match_locale,
    messages_for,
    parse_accept_language,
    placeholders,
    plural_category,
    tr,
    use_locale,
)
from secforge.i18n.core import Message, register
from secforge.i18n.messages import AREAS

PT = messages_for("pt-BR")


@pytest.mark.parametrize("locale", [loc for loc in LOCALES if loc != "pt-BR"])
def test_catalog_has_same_keys_and_params_as_portuguese(locale: str) -> None:
    other = messages_for(locale)  # type: ignore[arg-type]
    assert set(other) == set(PT), "chaves diferentes do português"
    for key, source in PT.items():
        assert placeholders(other[key]) == placeholders(source), key
        texts = [other[key]] if isinstance(other[key], str) else list(other[key].values())  # type: ignore[union-attr]
        assert all(text.strip() for text in texts), key  # type: ignore[union-attr]


def test_plural_messages_have_the_forms_of_each_language() -> None:
    needed = {"pt-BR": {"one", "other"}, "en": {"one", "other"}, "zh-CN": {"other"}}
    needed["ru"] = {"one", "few", "many"}
    for locale, forms in needed.items():
        for key, message in messages_for(locale).items():  # type: ignore[arg-type]
            if not isinstance(message, str):
                assert forms <= set(message), key


def test_every_area_is_registered() -> None:
    for module in AREAS:
        assert any(key.startswith(module.AREA + ".") for key in PT) or not module.MESSAGES["pt-BR"]


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("en-US", "en"),
        ("en_US.UTF-8", "en"),
        ("pt_BR.UTF-8", "pt-BR"),
        ("pt", "pt-BR"),
        ("zh-Hans-CN", "zh-CN"),
        ("zh_CN.UTF-8", "zh-CN"),
        ("ru_RU.UTF-8", "ru"),
        ("C.UTF-8", None),
        ("POSIX", None),
        ("enx", None),
        ("", None),
    ],
)
def test_match_locale(tag: str, expected: str | None) -> None:
    assert match_locale(tag) == expected


def test_accept_language_respects_quality_and_skips_unsupported() -> None:
    assert parse_accept_language("fr-FR,ru;q=0.8,en;q=0.9") == "en"
    assert parse_accept_language("de, zh-CN;q=0.5") == "zh-CN"
    assert parse_accept_language("en;q=0, ru") == "ru"
    assert parse_accept_language("fr") is None
    assert parse_accept_language(None) is None
    assert parse_accept_language("en;q=abc") == "en"  # q inválido não derruba a requisição
    assert parse_accept_language("x," * 10_000 + "ru") is None  # cabeçalho enorme é cortado


def test_locale_from_env_order_and_default() -> None:
    assert locale_from_env({}) == DEFAULT_LOCALE
    assert locale_from_env({"LANG": "ru_RU.UTF-8"}) == "ru"
    assert locale_from_env({"LANG": "ru_RU.UTF-8", "LC_ALL": "en_US.UTF-8"}) == "en"
    assert locale_from_env({"LANG": "en_US.UTF-8", "SECFORGE_LANG": "zh-CN"}) == "zh-CN"
    assert locale_from_env({"LANG": "en_US.UTF-8", "SECFORGE_LANG": "klingon"}) == "en"
    assert locale_from_env({"LANG": "C.UTF-8"}) == DEFAULT_LOCALE


def test_suite_runs_in_portuguese() -> None:
    assert get_locale() == "pt-BR"


@pytest.mark.parametrize(
    ("locale", "count", "expected"),
    [
        ("pt-BR", 0, "one"),
        ("pt-BR", 1, "one"),
        ("pt-BR", 2, "other"),
        ("en", 1, "one"),
        ("en", 0, "other"),
        ("zh-CN", 1, "other"),
        ("ru", 1, "one"),
        ("ru", 21, "one"),
        ("ru", 11, "many"),
        ("ru", 3, "few"),
        ("ru", 13, "many"),
        ("ru", 5, "many"),
    ],
)
def test_plural_category(locale: str, count: int, expected: str) -> None:
    assert plural_category(locale, count) == expected  # type: ignore[arg-type]


def test_tr_interpolates_falls_back_and_uses_context(monkeypatch: pytest.MonkeyPatch) -> None:
    # catálogo isolado: não polui os catálogos reais conferidos pelos outros testes
    monkeypatch.setattr(core, "_messages", {locale: {} for locale in LOCALES})
    monkeypatch.setattr(core, "_areas", set())
    catalog: dict[str, dict[str, Message]] = {
        "pt-BR": {
            "hello": "Olá, {name}! {missing}",
            "only_pt": "só em português",
            "items": {"one": "{count} item", "other": "{count} itens"},
            "json": 'use {"a": 1}',
        },
        "en": {
            "hello": "Hello, {name}! {missing}",
            "items": {"one": "{count} item", "other": "{count} items"},
        },
        "ru": {
            "items": {
                "one": "{count} элемент",
                "few": "{count} элемента",
                "many": "{count} элементов",
            }
        },
    }
    register("test_core", catalog)
    assert tr("test_core.hello", name="Ana") == "Olá, Ana! {missing}"
    with use_locale("en"):
        assert get_locale() == "en"
        assert tr("test_core.hello", name="Ana") == "Hello, Ana! {missing}"
        assert tr("test_core.only_pt") == "só em português"
        assert tr("test_core.items", count=2) == "2 items"
    assert get_locale() == "pt-BR"
    assert tr("test_core.items", locale="ru", count=22) == "22 элемента"
    assert tr("test_core.items", locale="ru", count=25) == "25 элементов"
    assert tr("test_core.json") == 'use {"a": 1}'
    assert tr("test_core.unknown") == "test_core.unknown"
    with pytest.raises(ValueError, match="repetida"):
        register("test_core", catalog)
