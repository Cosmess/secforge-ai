"""Sessões autenticadas do navegador guardadas cifradas e com prazo (ADR-0035)."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from secforge.domain import AuditEventType, Channel, Environment, TargetDefinition
from secforge.store import ConflictError, NotFoundError, Project, Store
from secforge.store.db import DB_FILENAME
from secforge.store.repository import MAX_BROWSER_SESSION_BYTES
from tests.conftest import NOW
from tests.store.conftest import ACTOR, make_target

# Montado em tempo de execução: valor sintético com cara de cookie (gitleaks).
COOKIE_VALUE = "-".join(("cookie", "sintetico", "de", "sessao", "9f3a"))
STATE = '{"cookies":[{"name":"lab_auth","value":"' + COOKIE_VALUE + '"}],"origins":[]}'
LATER = NOW + timedelta(hours=8)


@pytest.fixture
def target(store: Store, project: Project) -> TargetDefinition:
    return store.create_target(
        project.id, make_target("web", Environment.STAGING), at=NOW, actor=ACTOR
    )


def save(store: Store, target_id: str = "web", state: str = STATE) -> None:
    store.save_browser_session(
        target_id,
        state,
        approval_id="apr-web",
        cookies=1,
        origins=0,
        at=NOW,
        expires_at=LATER,
        actor=ACTOR,
    )


def test_session_is_sealed_and_only_resolved_within_its_validity(
    store: Store, target: TargetDefinition, tmp_path: Path
) -> None:
    assert store.get_browser_session("web") is None
    save(store)
    info = store.get_browser_session("web")
    assert info is not None
    assert (info.cookies, info.origins, info.approval_id) == (1, 0, "apr-web")
    assert "value" not in info.model_dump_json()
    assert store.resolve_browser_session("web", NOW + timedelta(hours=1)) == STATE
    assert store.resolve_browser_session("web", LATER) is None  # vencida
    assert store.get_browser_session("web") is not None  # metadados continuam visíveis

    # O banco guarda só o texto cifrado.
    db = sqlite3.connect(tmp_path / "data" / DB_FILENAME)
    try:
        dump = "\n".join(db.iterdump())
    finally:
        db.close()
    assert COOKIE_VALUE not in dump


def test_saving_again_replaces_and_delete_removes(store: Store, target: TargetDefinition) -> None:
    save(store)
    save(store, state=STATE.replace("lab_auth", "outro"))
    assert "outro" in (store.resolve_browser_session("web", NOW) or "")
    store.delete_browser_session("web", at=NOW, actor=ACTOR)
    assert store.get_browser_session("web") is None
    with pytest.raises(NotFoundError):
        store.delete_browser_session("web", at=NOW, actor=ACTOR)
    kinds = [e.type for e in store.list_audit()]
    assert kinds.count(AuditEventType.BROWSER_SESSION_STORED) == 2
    assert AuditEventType.BROWSER_SESSION_DELETED in kinds
    assert all(COOKIE_VALUE not in str(e.data) for e in store.list_audit())


def test_only_browser_targets_and_bounded_sessions(
    store: Store, project: Project, target: TargetDefinition
) -> None:
    http = make_target("api", Environment.STAGING).model_copy(update={"channel": Channel.HTTP})
    store.create_target(project.id, http, at=NOW, actor=ACTOR)
    with pytest.raises(ConflictError):
        save(store, "api")
    with pytest.raises(NotFoundError):
        save(store, "inexistente")
    with pytest.raises(ValueError, match="maior que"):
        save(store, state="x" * (MAX_BROWSER_SESSION_BYTES + 1))
    with pytest.raises(ValueError, match="vencer depois"):
        store.save_browser_session(
            "web",
            STATE,
            approval_id="apr-web",
            cookies=1,
            origins=0,
            at=NOW,
            expires_at=NOW,
            actor=ACTOR,
        )
