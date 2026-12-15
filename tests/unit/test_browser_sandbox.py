"""Falha de sandbox no lançamento vira BrowserSandboxError, nunca um fallback (ADR-0014)."""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("playwright")

from playwright.async_api import Error as PlaywrightError

from secforge.adapters.base import BrowserSandboxError
from secforge.adapters.browser import adapter as adapter_module
from secforge.lab import lab_policy_engine, lab_scope_approval
from secforge.lab.profile import lab_browser_profile


class _FakeChromium:
    def __init__(self, message: str) -> None:
        self.message = message
        self.calls: list[dict[str, Any]] = []

    async def launch(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)
        raise PlaywrightError(self.message)


class _FakePlaywright:
    def __init__(self, chromium: _FakeChromium) -> None:
        self.chromium = chromium

    async def stop(self) -> None:
        return None


def _install_fake(monkeypatch: pytest.MonkeyPatch, message: str) -> _FakeChromium:
    chromium = _FakeChromium(message)

    class _Starter:
        async def start(self) -> _FakePlaywright:
            return _FakePlaywright(chromium)

    monkeypatch.setattr(adapter_module, "async_playwright", _Starter)
    return chromium


def _adapter(**kwargs: bool) -> adapter_module.BrowserAdapter:
    profile = lab_browser_profile("http://lab-chat.secforge.test:8080/chat")
    return adapter_module.BrowserAdapter(
        profile, lab_policy_engine(), lab_scope_approval(), **kwargs
    )


async def test_launch_requests_sandbox_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    chromium = _install_fake(monkeypatch, "Target page, context or browser has been closed")
    with pytest.raises(BrowserSandboxError, match="seccomp"):
        async with _adapter():
            pass
    assert chromium.calls[0]["chromium_sandbox"] is True
    assert len(chromium.calls) == 1, "não pode haver nova tentativa sem sandbox"


async def test_missing_executable_is_not_reported_as_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake(monkeypatch, "Executable doesn't exist at /x/chrome-headless-shell")
    with pytest.raises(PlaywrightError):
        async with _adapter(sandbox=True):
            pass


async def test_without_sandbox_launch_errors_pass_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chromium = _install_fake(monkeypatch, "boom")
    with pytest.raises(PlaywrightError):
        async with _adapter(sandbox=False):
            pass
    assert chromium.calls[0]["chromium_sandbox"] is False
