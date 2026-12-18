"""Regras puras do login manual (ADR-0035): ações aceitas e filtro do storage state."""

from __future__ import annotations

from datetime import timedelta

import pytest

pytest.importorskip("playwright")

from secforge.adapters.browser.login import (
    MAX_TYPE_CHARS,
    CapturedSession,
    LoginAction,
    LoginError,
    filter_state,
)
from secforge.domain import Environment, ScopeApproval
from tests.conftest import NOW

APPROVAL = ScopeApproval(
    id="apr-web",
    target_id="web",
    owner="Equipe",
    purpose="Avaliação autorizada",
    environment=Environment.STAGING,
    allowed_hosts=("app.example.test", "login.example.test"),
    valid_from=NOW,
    valid_until=NOW + timedelta(hours=1),
)


@pytest.mark.parametrize(
    "action",
    [
        LoginAction("click", x=10, y=10),
        LoginAction("type", text="usuario"),
        LoginAction("press", key="Enter"),
        LoginAction("press", key="Tab"),
        LoginAction("scroll", dy=-400),
    ],
)
def test_accepted_actions(action: LoginAction) -> None:
    action.validate()


@pytest.mark.parametrize(
    "action",
    [
        LoginAction("click", x=1280, y=10),
        LoginAction("click", x=-1, y=10),
        LoginAction("type", text=""),
        LoginAction("type", text="x" * (MAX_TYPE_CHARS + 1)),
        LoginAction("press", key="Control+a"),
        LoginAction("press", key="F12"),
        LoginAction("scroll", dy=5000),
    ],
)
def test_rejected_actions(action: LoginAction) -> None:
    with pytest.raises(LoginError):
        action.validate()


def test_state_keeps_only_hosts_of_the_approval() -> None:
    raw = {
        "cookies": [
            {"name": "a", "domain": "app.example.test"},
            {"name": "b", "domain": ".example.test"},  # vale para os hosts autorizados
            {"name": "c", "domain": "tracker.test"},
            {"name": "d", "domain": "other.example.test"},
            "lixo",
        ],
        "origins": [
            {"origin": "https://login.example.test", "localStorage": []},
            {"origin": "https://cdn.example.test", "localStorage": []},
        ],
    }
    state, cookies, origins = filter_state(raw, APPROVAL)
    assert [c["name"] for c in state["cookies"]] == ["a", "b"]
    assert [o["origin"] for o in state["origins"]] == ["https://login.example.test"]
    assert (cookies, origins) == (2, 1)


def test_captured_session_never_shows_its_content() -> None:
    secret = "-".join(("valor", "do", "cookie"))
    captured = CapturedSession("web", "apr-web", f'{{"v":"{secret}"}}', 1, 0)
    assert secret not in repr(captured)
