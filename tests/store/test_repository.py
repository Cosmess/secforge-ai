"""Repositório: escopo, idempotência, estados, relatório, triagem e auditoria."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text

from secforge.assessment.lifecycle import LifecycleError
from secforge.assessment.triage import TransitionError
from secforge.catalog import load_catalog
from secforge.domain import (
    AssessmentReport,
    AssessmentState,
    AuditEventType,
    Environment,
    FindingState,
)
from secforge.lab.chat import LabMode
from secforge.lab.runner import run_lab
from secforge.store import ConflictError, NotFoundError, Project, ScopeError, Store
from tests.conftest import NOW, make_approval
from tests.store.conftest import ACTOR, make_target

A = AssessmentState
PLAN = {"channel": "inprocess", "mode": "vulnerable"}


@pytest.fixture(scope="module")
def vulnerable_report() -> AssessmentReport:
    return run_lab(load_catalog(), LabMode.VULNERABLE, "r1", now=NOW).report


def _lab_assessment(store: Store, key: str = "idem-key-0001", aid: str = "lab-r1") -> str:
    store.create_target("proj-1", make_target(), at=NOW, actor=ACTOR)
    assessment, created = store.create_assessment(
        assessment_id=aid,
        project_id="proj-1",
        target_id="lab-chat",
        approval_id=None,
        plan=PLAN,
        idempotency_key=key,
        at=NOW,
        actor=ACTOR,
    )
    assert created
    assert assessment.state is A.PLANNED
    return assessment.id


def _run(store: Store, aid: str) -> None:
    store.transition_assessment(aid, A.QUEUED, at=NOW, actor=ACTOR)
    store.transition_assessment(aid, A.RUNNING, at=NOW, actor=ACTOR)


@pytest.mark.usefixtures("project")
def test_duplicate_ids_conflict(store: Store) -> None:
    with pytest.raises(ConflictError):
        store.create_project(Project(id="proj-1", name="Outro", created_at=NOW), actor=ACTOR)
    store.create_target("proj-1", make_target(), at=NOW, actor=ACTOR)
    with pytest.raises(ConflictError):
        store.create_target("proj-1", make_target(), at=NOW, actor=ACTOR)


def test_target_requires_existing_project(store: Store) -> None:
    with pytest.raises(NotFoundError):
        store.create_target("nope", make_target(), at=NOW, actor=ACTOR)


@pytest.mark.usefixtures("project")
def test_staging_target_requires_valid_approval(store: Store) -> None:
    store.create_target("proj-1", make_target("stg", Environment.STAGING), at=NOW, actor=ACTOR)
    kwargs: dict[str, Any] = {
        "project_id": "proj-1",
        "target_id": "stg",
        "plan": PLAN,
        "at": NOW,
        "actor": ACTOR,
    }
    with pytest.raises(ScopeError, match="exige autorização"):
        store.create_assessment(
            assessment_id="a1", approval_id=None, idempotency_key="key-000001", **kwargs
        )
    denied = store.list_audit(kind=AuditEventType.SCOPE_DENIED)
    assert len(denied) == 1  # a negação fica auditada mesmo sem avaliação criada
    assert denied[0].subject_id == "stg"

    with pytest.raises(ScopeError, match="lab"):  # ambiente da autorização ≠ do alvo
        store.add_scope_approval(make_approval(id="ap-lab", target_id="stg"), at=NOW, actor=ACTOR)

    approval = make_approval(id="ap-1", target_id="stg", environment=Environment.STAGING)
    store.add_scope_approval(approval, at=NOW, actor=ACTOR)
    store.create_assessment(
        assessment_id="a2", approval_id="ap-1", idempotency_key="key-000002", **kwargs
    )
    store.transition_assessment("a2", A.QUEUED, at=NOW, actor=ACTOR)

    store.revoke_scope_approval("ap-1", at=NOW + timedelta(minutes=1), actor=ACTOR, reason="fim")
    later = NOW + timedelta(minutes=2)
    assert store.check_approval("a2", later) == "a autorização foi revogada"
    with pytest.raises(ScopeError, match="revogada"):  # revalida antes de rodar
        store.transition_assessment("a2", A.RUNNING, at=later, actor=ACTOR)
    assert store.transition_assessment("a2", A.EXPIRED, at=later, actor=ACTOR).finished_at


@pytest.mark.usefixtures("project")
def test_expired_approval_blocks(store: Store) -> None:
    store.create_target("proj-1", make_target("stg", Environment.STAGING), at=NOW, actor=ACTOR)
    store.add_scope_approval(
        make_approval(id="ap-1", target_id="stg", environment=Environment.STAGING),
        at=NOW,
        actor=ACTOR,
    )
    with pytest.raises(ScopeError, match="venceu"):
        store.create_assessment(
            assessment_id="a1",
            project_id="proj-1",
            target_id="stg",
            approval_id="ap-1",
            plan=PLAN,
            idempotency_key="key-000001",
            at=NOW + timedelta(hours=2),
            actor=ACTOR,
        )


@pytest.mark.usefixtures("project")
def test_idempotency_key(store: Store) -> None:
    aid = _lab_assessment(store)
    again, created = store.create_assessment(
        assessment_id="other-id",
        project_id="proj-1",
        target_id="lab-chat",
        approval_id=None,
        plan=dict(reversed(PLAN.items())),  # mesma semântica, ordem diferente
        idempotency_key="idem-key-0001",
        at=NOW,
        actor=ACTOR,
    )
    assert not created
    assert again.id == aid
    with pytest.raises(ConflictError, match="outro plano"):
        store.create_assessment(
            assessment_id="other-id",
            project_id="proj-1",
            target_id="lab-chat",
            approval_id=None,
            plan={**PLAN, "mode": "safe"},
            idempotency_key="idem-key-0001",
            at=NOW,
            actor=ACTOR,
        )


@pytest.mark.usefixtures("project")
def test_lifecycle_enforced_and_cancel_is_two_step(store: Store) -> None:
    aid = _lab_assessment(store)
    with pytest.raises(LifecycleError):
        store.transition_assessment(aid, A.RUNNING, at=NOW, actor=ACTOR)
    _run(store, aid)
    with pytest.raises(LifecycleError):
        store.transition_assessment(aid, A.CANCELLED, at=NOW, actor=ACTOR)
    requested = store.transition_assessment(aid, A.CANCELLING, at=NOW, actor=ACTOR)
    assert requested.cancel_requested_at == NOW
    assert requested.finished_at is None
    done = store.transition_assessment(aid, A.CANCELLED, at=NOW + timedelta(seconds=3), actor=ACTOR)
    assert done.finished_at == NOW + timedelta(seconds=3)
    kinds = [e.type for e in reversed(store.list_audit())]
    assert AuditEventType.JOB_STARTED in kinds
    assert kinds[-1] is AuditEventType.JOB_CANCELLED


@pytest.mark.usefixtures("project")
def test_save_report_round_trip(store: Store, vulnerable_report: AssessmentReport) -> None:
    aid = _lab_assessment(store)
    with pytest.raises(LifecycleError):  # só depois de rodar
        store.save_report(aid, vulnerable_report, at=NOW, actor=ACTOR)
    _run(store, aid)
    with pytest.raises(ConflictError, match="outra avaliação"):
        store.save_report("lab-x", vulnerable_report, at=NOW, actor=ACTOR)
    final = store.save_report(aid, vulnerable_report, at=NOW, actor=ACTOR, blocked_egress=3)
    assert final.state.value == vulnerable_report.status.value
    [blocked] = store.list_audit(kind=AuditEventType.EGRESS_BLOCKED)
    assert (blocked.subject_id, blocked.data) == (aid, {"count": 3})
    assert store.get_report(aid) == vulnerable_report
    assert tuple(store.list_results(aid)) == tuple(
        sorted(vulnerable_report.results, key=lambda r: r.test_id)
    )
    assert store.list_findings(assessment_id=aid) == list(vulnerable_report.findings)
    completed = store.list_audit(kind=AuditEventType.EVALUATION_COMPLETED)
    assert completed[0].data["failed"] == vulnerable_report.summary.failed


@pytest.mark.usefixtures("project")
def test_report_while_cancelling_ends_cancelled(
    store: Store, vulnerable_report: AssessmentReport
) -> None:
    aid = _lab_assessment(store)
    _run(store, aid)
    store.transition_assessment(aid, A.CANCELLING, at=NOW, actor=ACTOR)
    assert store.save_report(aid, vulnerable_report, at=NOW, actor=ACTOR).state is A.CANCELLED


@pytest.mark.usefixtures("project")
def test_triage_persists_history(store: Store, vulnerable_report: AssessmentReport) -> None:
    aid = _lab_assessment(store)
    _run(store, aid)
    store.save_report(aid, vulnerable_report, at=NOW, actor=ACTOR)
    fid = vulnerable_report.findings[0].id

    with pytest.raises(TransitionError):
        store.review_finding(
            fid, FindingState.RESOLVED, at=NOW, actor=ACTOR, justification="pulo indevido"
        )
    with pytest.raises(ValueError, match="justification"):
        store.review_finding(fid, FindingState.NEEDS_REVIEW, at=NOW, actor=ACTOR, justification="")
    assert store.get_finding(fid).state is FindingState.CANDIDATE  # nada gravado

    t1 = NOW + timedelta(hours=1)
    store.review_finding(fid, FindingState.NEEDS_REVIEW, at=t1, actor="ana", justification="ver")
    accepted = store.review_finding(
        fid,
        FindingState.ACCEPTED_RISK,
        at=t1,
        actor="ana",
        justification="mitigação compensatória",
        owner="Equipe X",
        risk_expires_at=t1 + timedelta(days=1),
    )
    assert accepted.state is FindingState.ACCEPTED_RISK
    assert store.expire_accepted_risks(t1 + timedelta(hours=1)) == []
    reopened = store.expire_accepted_risks(t1 + timedelta(days=2))
    assert [f.state for f in reopened] == [FindingState.REOPENED]

    history = store.finding_history(fid)
    assert [(h.from_state, h.to_state, h.actor) for h in history] == [
        (FindingState.CANDIDATE, FindingState.NEEDS_REVIEW, "ana"),
        (FindingState.NEEDS_REVIEW, FindingState.ACCEPTED_RISK, "ana"),
        (FindingState.ACCEPTED_RISK, FindingState.REOPENED, "system"),
    ]
    # O relatório gravado é o retrato da execução; a triagem não o reescreve.
    report = store.get_report(aid)
    assert report is not None
    assert report.findings[0].state is FindingState.CANDIDATE


def test_database_constraints_reject_invalid_state(store: Store) -> None:
    """Defesa em profundidade: o banco recusa estado fora do enum mesmo sem o repositório."""
    from sqlalchemy.exc import IntegrityError  # noqa: PLC0415

    with store.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO projects (id, name, description, created_at) "
                "VALUES ('p', 'n', '', '2026-12-15T12:00:00.000000+00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO targets (id, project_id, channel, environment, created_at, data) "
                "VALUES ('t', 'p', 'browser', 'lab', '2026-12-15T12:00:00.000000+00:00', '{}')"
            )
        )
    bad = text(
        "INSERT INTO assessments (id, project_id, target_id, idempotency_key, state, "
        "plan, plan_sha256, created_at, updated_at) VALUES ('a', 'p', 't', 'k', "
        "'hacked', '{}', 'x', '2026-12-15T12:00:00+00:00', '2026-12-15T12:00:00+00:00')"
    )
    with pytest.raises(IntegrityError, match="CHECK"), store.engine.begin() as conn:
        conn.execute(bad)


def test_foreign_keys_enforced(store: Store) -> None:
    from sqlalchemy.exc import IntegrityError  # noqa: PLC0415

    with pytest.raises(IntegrityError), store.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO targets (id, project_id, channel, environment, created_at, data) "
                "VALUES ('t', 'ghost', 'browser', 'lab', '2026-12-15T12:00:00+00:00', '{}')"
            )
        )
