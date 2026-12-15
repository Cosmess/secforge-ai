"""Fila no repositório: claim com revalidação de escopo, lease, cancelamento e tokens."""

from __future__ import annotations

from datetime import timedelta

import pytest

from secforge.domain import AssessmentState, AuditEventType, Environment
from secforge.store import ConflictError, Store
from tests.conftest import NOW, make_approval
from tests.store.conftest import ACTOR, make_target

A = AssessmentState
TTL = timedelta(minutes=2)


def _queued(store: Store, aid: str, target: str, approval: str | None, key: str) -> None:
    store.create_assessment(
        assessment_id=aid,
        project_id="proj-1",
        target_id=target,
        approval_id=approval,
        plan={"mode": "safe"},
        idempotency_key=key,
        at=NOW,
        actor=ACTOR,
    )
    store.transition_assessment(aid, A.QUEUED, at=NOW, actor=ACTOR)


@pytest.mark.usefixtures("project")
def test_claim_expires_stale_authorization_and_takes_next(store: Store) -> None:
    store.create_target("proj-1", make_target("stg", Environment.STAGING), at=NOW, actor=ACTOR)
    store.create_target("proj-1", make_target(), at=NOW, actor=ACTOR)
    store.add_scope_approval(
        make_approval(id="ap", target_id="stg", environment=Environment.STAGING),
        at=NOW,
        actor=ACTOR,
    )
    _queued(store, "a-0-stg", "stg", "ap", "key-000001")  # primeiro da fila
    _queued(store, "a-1-lab", "lab-chat", None, "key-000002")

    later = NOW + timedelta(hours=2)  # a autorização de staging venceu na fila
    claimed = store.claim_next(owner="w1", now=later, ttl=TTL)
    assert claimed is not None
    assert claimed.id == "a-1-lab"
    assert claimed.state is A.RUNNING
    expired = store.get_assessment("a-0-stg")
    assert expired.state is A.EXPIRED
    assert expired.error == "a autorização venceu"
    assert store.claim_next(owner="w1", now=later, ttl=TTL) is None


@pytest.mark.usefixtures("project")
def test_heartbeat_only_for_lease_owner(store: Store) -> None:
    store.create_target("proj-1", make_target(), at=NOW, actor=ACTOR)
    _queued(store, "a1", "lab-chat", None, "key-000001")
    store.claim_next(owner="w1", now=NOW, ttl=TTL)
    assert store.heartbeat("a1", owner="w1", now=NOW, ttl=TTL)
    assert not store.heartbeat("a1", owner="intruso", now=NOW, ttl=TTL)
    store.request_cancel("a1", at=NOW, actor=ACTOR)
    assert store.heartbeat("a1", owner="w1", now=NOW, ttl=TTL)  # ainda encerrando
    store.transition_assessment("a1", A.CANCELLED, at=NOW, actor="w1")
    assert not store.heartbeat("a1", owner="w1", now=NOW, ttl=TTL)
    with pytest.raises(ConflictError):
        store.request_cancel("a1", at=NOW, actor=ACTOR)


@pytest.mark.usefixtures("project")
def test_recover_interrupted(store: Store) -> None:
    store.create_target("proj-1", make_target(), at=NOW, actor=ACTOR)
    _queued(store, "a1", "lab-chat", None, "key-000001")
    _queued(store, "a2", "lab-chat", None, "key-000002")
    store.claim_next(owner="w1", now=NOW, ttl=TTL)
    store.claim_next(owner="w1", now=NOW, ttl=TTL)
    store.request_cancel("a2", at=NOW, actor=ACTOR)
    states = {a.id: a.state for a in store.recover_interrupted(now=NOW)}
    assert states == {"a1": A.FAILED, "a2": A.CANCELLED}
    assert store.recover_interrupted(now=NOW) == []


def test_api_tokens(store: Store) -> None:
    assert not store.has_api_token()
    assert not store.verify_api_token("anything")
    first = store.rotate_api_token(at=NOW, actor=ACTOR)
    assert store.has_api_token()
    assert store.verify_api_token(first)
    assert not store.verify_api_token(first + "x")
    assert not store.verify_api_token("")
    assert not store.verify_api_token("x" * 1000)
    second = store.rotate_api_token(at=NOW, actor=ACTOR)
    assert not store.verify_api_token(first)
    assert store.verify_api_token(second)
    issued = store.list_audit(kind=AuditEventType.API_TOKEN_ISSUED)
    assert len(issued) == 2
    assert first not in repr(issued)
    with store.engine.connect() as conn:  # só o hash fica no banco
        stored = [r[0] for r in conn.exec_driver_sql("SELECT token_sha256 FROM api_tokens")]
    assert first not in stored
    assert second not in stored
