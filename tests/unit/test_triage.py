"""Ciclo de vida de findings: transições permitidas e exigências de cada estado."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from secforge.assessment.triage import (
    ALLOWED_TRANSITIONS,
    TransitionError,
    expire_accepted_risk,
    transition,
)
from secforge.catalog import load_catalog
from secforge.domain import Finding, FindingState
from secforge.lab.chat import LabMode
from secforge.lab.runner import run_lab

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
S = FindingState


@pytest.fixture(scope="module")
def candidate() -> Finding:
    report = run_lab(load_catalog(), LabMode.VULNERABLE, "triage", now=NOW).report
    return report.findings[0]


def test_every_state_has_rules_and_candidate_is_the_entry_point() -> None:
    assert set(ALLOWED_TRANSITIONS) == set(FindingState)
    assert S.CANDIDATE not in {to for dests in ALLOWED_TRANSITIONS.values() for to in dests}


def test_review_then_confirm_then_resolve(candidate: Finding) -> None:
    f = transition(candidate, S.NEEDS_REVIEW, at=NOW)
    f = transition(f, S.CONFIRMED, at=NOW + timedelta(hours=1))
    f = transition(f, S.RESOLVED, at=NOW + timedelta(days=1))
    assert f.state is S.RESOLVED
    assert f.updated_at == NOW + timedelta(days=1)
    assert transition(f, S.REOPENED, at=NOW + timedelta(days=2)).state is S.REOPENED


@pytest.mark.parametrize(
    ("start", "to"),
    [(S.CANDIDATE, S.RESOLVED), (S.CANDIDATE, S.REOPENED), (S.RESOLVED, S.CONFIRMED)],
)
def test_forbidden_transitions(candidate: Finding, start: FindingState, to: FindingState) -> None:
    f = candidate
    if start is S.RESOLVED:
        f = transition(transition(f, S.CONFIRMED, at=NOW), S.RESOLVED, at=NOW)
    with pytest.raises(TransitionError, match="não é permitida"):
        transition(f, to, at=NOW)


def test_accepted_risk_requires_owner_and_future_expiry(candidate: Finding) -> None:
    with pytest.raises(TransitionError, match="responsável e expiração"):
        transition(candidate, S.ACCEPTED_RISK, at=NOW)
    with pytest.raises(TransitionError, match="futuro"):
        transition(candidate, S.ACCEPTED_RISK, at=NOW, owner="time-x", risk_expires_at=NOW)
    f = transition(
        candidate,
        S.ACCEPTED_RISK,
        at=NOW,
        owner="time-x",
        risk_expires_at=NOW + timedelta(days=30),
    )
    assert (f.owner, f.risk_expires_at) == ("time-x", NOW + timedelta(days=30))


def test_expired_accepted_risk_is_reopened(candidate: Finding) -> None:
    f = transition(
        candidate, S.ACCEPTED_RISK, at=NOW, owner="time-x", risk_expires_at=NOW + timedelta(days=1)
    )
    assert expire_accepted_risk(f, NOW).state is S.ACCEPTED_RISK
    reopened = expire_accepted_risk(f, NOW + timedelta(days=2))
    assert reopened.state is S.REOPENED
    assert reopened.risk_expires_at is None


def test_transition_cannot_go_back_in_time(candidate: Finding) -> None:
    with pytest.raises(TransitionError, match="anterior"):
        transition(candidate, S.NEEDS_REVIEW, at=NOW - timedelta(seconds=1))


def test_confirming_without_evidence_is_rejected(candidate: Finding) -> None:
    bare = candidate.model_copy(update={"evidence_refs": ()})
    with pytest.raises(TransitionError, match="evidência"):
        transition(bare, S.CONFIRMED, at=NOW)
