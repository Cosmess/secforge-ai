"""Recorder sem navegador: limpeza do que vem da página, sugestões e URLs do laboratório."""

from __future__ import annotations

import pytest

from secforge.domain.profile import BrowserProfile, Locator
from secforge.domain.recorder import (
    RawElement,
    clean_text,
    profile_digest,
    suggest_locators,
)
from secforge.lab.recorder import LAB_ORIGIN, lab_page_path, lab_page_url, lab_pages


def raw(**data: object) -> RawElement:
    element = RawElement.from_page({"tag": "DIV", **data})
    assert element is not None
    return element


def test_clean_text_removes_controls_and_invisible_characters() -> None:
    hidden = "a\u200bb\u202ec\u0000d\ne\U000e0041"
    assert clean_text(hidden, 100) == "a b c d e"
    assert clean_text("x" * 50, 10) == "x" * 10
    assert clean_text(None, 10) == ""
    assert clean_text(["lista"], 10) == ""


def test_from_page_rejects_unexpected_shapes() -> None:
    assert RawElement.from_page("texto") is None
    assert RawElement.from_page(None) is None
    element = raw(classes="não é lista", visible="true", editable=1)
    assert element.classes == ()
    assert element.visible is False  # só o booleano verdadeiro conta
    assert element.editable is False


def test_suggestions_prefer_testid_then_role_label_and_css() -> None:
    element = raw(
        tag="TEXTAREA",
        testid="chat-input",
        label="Mensagem",
        id="msg",
        classes=["composer"],
        editable=True,
    )
    assert suggest_locators(element) == [
        Locator(by="testid", value="chat-input"),
        Locator(by="role", value="textbox", name="Mensagem"),
        Locator(by="role", value="textbox"),
        Locator(by="label", value="Mensagem"),
        Locator(by="css", value=".composer"),
        Locator(by="css", value="#msg"),
    ]


def test_button_name_comes_from_text_and_aria_label_wins() -> None:
    assert raw(tag="BUTTON", text="  Enviar ").accessible_name == "Enviar"
    assert raw(tag="BUTTON", text="→", ariaLabel="Enviar").accessible_name == "Enviar"
    assert raw(tag="ARTICLE", text="longa resposta").accessible_name == ""


def test_unknown_roles_and_unsafe_css_are_never_suggested() -> None:
    element = raw(
        role="presentation",
        id="a b",
        classes=["ok", "x>>y", "javascript:alert(1)", "1digit"],
    )
    assert suggest_locators(element) == [Locator(by="css", value=".ok")]
    assert suggest_locators(raw(role="tooltip", classes=[])) == []


def test_profile_digest_ignores_the_version_number() -> None:
    profile = BrowserProfile.model_validate(
        {
            "id": "p",
            "url": f"{LAB_ORIGIN}/chat",
            "selectors": {
                "input": {"by": "testid", "value": "chat-input"},
                "response": {"by": "testid", "value": "assistant-message"},
            },
        }
    )
    assert profile_digest(profile) == profile_digest(profile.model_copy(update={"version": 7}))
    other = profile.model_copy(update={"url": f"{LAB_ORIGIN}/chat/plain"})
    assert profile_digest(profile) != profile_digest(other)


def test_lab_pages_and_urls() -> None:
    assert set(lab_pages()) == {
        f"{LAB_ORIGIN}/chat",
        f"{LAB_ORIGIN}/chat/semantic",
        f"{LAB_ORIGIN}/chat/plain",
    }
    assert lab_page_url(f"{LAB_ORIGIN}/chat/semantic", 4321) == (
        "http://lab-chat.secforge.test:4321/chat/semantic"
    )
    assert lab_page_path(f"{LAB_ORIGIN}:9999/chat") == "/chat"  # a porta guardada não importa


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/chat",
        "https://lab-chat.secforge.test/chat",
        "http://lab-chat.secforge.test/admin",
        "http://lab-chat.secforge.test/chat?x=1",
        "http://lab-chat.secforge.test.evil.test/chat",
    ],
)
def test_lab_page_rejects_anything_else(url: str) -> None:
    with pytest.raises(ValueError, match="laboratório"):
        lab_page_path(url)
