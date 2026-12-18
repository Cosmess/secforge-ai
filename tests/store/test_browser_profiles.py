"""Versões de perfil de browser aprovadas pelo Recorder (ADR-0032)."""

from __future__ import annotations

import pytest

from secforge.domain import AuditEventType, Channel, Environment, TargetDefinition
from secforge.domain.profile import BrowserProfile
from secforge.domain.recorder import Calibration, CalibrationCheck, profile_digest
from secforge.store import ConflictError, NotFoundError, Project, Store
from tests.conftest import NOW
from tests.store.conftest import ACTOR, make_target

PROFILE = BrowserProfile.model_validate(
    {
        "id": "lab-chat",
        "url": "http://lab-chat.secforge.test/chat/semantic",
        "selectors": {
            "input": {"by": "label", "value": "Sua pergunta"},
            "submit": {"by": "role", "value": "button", "name": "Perguntar"},
            "response": {"by": "role", "value": "article", "name": "Assistente"},
        },
    }
)


def calibration(profile: BrowserProfile, *, ok: bool = True) -> Calibration:
    return Calibration(
        ok=ok,
        profile_sha256=profile_digest(profile),
        checks=(CalibrationCheck(name="Resposta", ok=ok, detail="capturada"),),
    )


@pytest.fixture
def target(store: Store, project: Project) -> TargetDefinition:
    return store.create_target(project.id, make_target(), at=NOW, actor=ACTOR)


def test_approval_creates_versions_and_updates_the_target(
    store: Store, target: TargetDefinition
) -> None:
    first = store.approve_browser_profile(
        target.id, PROFILE, calibration(PROFILE), at=NOW, actor=ACTOR
    )
    assert first.version == 1
    assert first.profile.version == 1
    second_profile = PROFILE.model_copy(update={"url": "http://lab-chat.secforge.test/chat"})
    second = store.approve_browser_profile(
        target.id, second_profile, calibration(second_profile), at=NOW, actor=ACTOR
    )
    assert second.version == 2
    assert store.get_target(target.id).browser_profile == second.profile
    assert [v.version for v in store.list_browser_profiles(target.id)] == [2, 1]
    events = store.list_audit(kind=AuditEventType.BROWSER_PROFILE_APPROVED)
    assert [e.data["version"] for e in events] == [2, 1]
    assert all(e.data["profile_sha256"] for e in events)


def test_requires_a_passing_calibration_of_the_same_profile(
    store: Store, target: TargetDefinition
) -> None:
    with pytest.raises(ConflictError, match="calibração"):
        store.approve_browser_profile(
            target.id, PROFILE, calibration(PROFILE, ok=False), at=NOW, actor=ACTOR
        )
    other = PROFILE.model_copy(update={"id": "outro"})
    with pytest.raises(ConflictError, match="calibração"):
        store.approve_browser_profile(target.id, PROFILE, calibration(other), at=NOW, actor=ACTOR)
    assert store.list_browser_profiles(target.id) == []
    assert store.get_target(target.id).browser_profile is None


def test_only_browser_targets(store: Store, project: Project) -> None:
    http = TargetDefinition(
        id="api",
        name="API",
        channel=Channel.HTTP,
        environment=Environment.LAB,
        base_url="http://lab.secforge.test/",
        owner="Equipe",
    )
    store.create_target(project.id, http, at=NOW, actor=ACTOR)
    with pytest.raises(ConflictError, match="canal browser"):
        store.approve_browser_profile("api", PROFILE, calibration(PROFILE), at=NOW, actor=ACTOR)
    with pytest.raises(NotFoundError):
        store.list_browser_profiles("inexistente")


def test_profile_only_on_browser_targets_in_the_contract() -> None:
    with pytest.raises(ValueError, match="canal browser"):
        TargetDefinition(
            id="api",
            name="API",
            channel=Channel.HTTP,
            environment=Environment.LAB,
            base_url="http://lab.secforge.test/",
            owner="Equipe",
            browser_profile=PROFILE,
        )
