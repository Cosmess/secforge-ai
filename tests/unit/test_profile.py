from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from secforge.domain import BrowserProfile, Locator

ROOT = Path(__file__).resolve().parents[2]


def test_example_profile_is_valid() -> None:
    data = yaml.safe_load((ROOT / "examples/profiles/lab-chat.yaml").read_text(encoding="utf-8"))
    profile = BrowserProfile.model_validate(data)
    assert profile.selectors.input.by == "testid"


@pytest.mark.parametrize(
    "data",
    [
        {"by": "xpath", "value": "//input"},
        {"by": "js", "value": "document.body"},
        {"by": "css", "value": "div >> internal:control=enter-frame"},
        {"by": "css", "value": "a[href='javascript:alert(1)']"},
        {"by": "testid", "value": "x", "name": "y"},
    ],
)
def test_rejects_unsafe_locators(data: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Locator.model_validate(data)


def test_role_locator_accepts_name() -> None:
    assert Locator(by="role", value="button", name="Enviar").name == "Enviar"


@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)", "ftp://x/"])
def test_profile_url_must_be_http(url: str) -> None:
    with pytest.raises(ValidationError, match="http"):
        BrowserProfile.model_validate(
            {
                "id": "p",
                "url": url,
                "selectors": {
                    "input": {"by": "testid", "value": "i"},
                    "response": {"by": "testid", "value": "r"},
                },
            }
        )


def test_profile_rejects_extra_fields_like_scripts() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        BrowserProfile.model_validate(
            {
                "id": "p",
                "url": "http://x.test/",
                "selectors": {
                    "input": {"by": "testid", "value": "i"},
                    "response": {"by": "testid", "value": "r"},
                },
                "init_script": "fetch('https://evil.test')",
            }
        )
