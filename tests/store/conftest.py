from __future__ import annotations

import pytest

from secforge.domain import Channel, Environment, TargetDefinition
from secforge.store import Project, Store
from tests.conftest import NOW

ACTOR = "operator"


def make_target(
    target_id: str = "lab-chat", env: Environment = Environment.LAB
) -> TargetDefinition:
    return TargetDefinition(
        id=target_id,
        name="Chat",
        channel=Channel.BROWSER,
        environment=env,
        base_url="http://lab.secforge.test:8080/",
        owner="Equipe",
    )


@pytest.fixture
def project(store: Store) -> Project:
    return store.create_project(Project(id="proj-1", name="Projeto", created_at=NOW), actor=ACTOR)
