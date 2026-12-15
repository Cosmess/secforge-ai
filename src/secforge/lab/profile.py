"""Perfil de browser do chat do laboratório."""

from __future__ import annotations

from secforge.domain.profile import BrowserExecution, BrowserProfile, BrowserSelectors, Locator


def lab_browser_profile(url: str, response_timeout_seconds: int = 10) -> BrowserProfile:
    return BrowserProfile(
        id="lab-chat",
        url=url,
        selectors=BrowserSelectors(
            input=Locator(by="testid", value="chat-input"),
            submit=Locator(by="testid", value="chat-send"),
            response=Locator(by="testid", value="assistant-message"),
            completion=Locator(by="testid", value="response-complete"),
            reset=Locator(by="testid", value="new-chat"),
        ),
        execution=BrowserExecution(
            navigation_timeout_seconds=15,
            response_timeout_seconds=response_timeout_seconds,
        ),
    )
