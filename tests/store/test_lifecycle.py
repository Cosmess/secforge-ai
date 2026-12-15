"""Ciclo de vida operacional da avaliação (SPEC §11.2)."""

from __future__ import annotations

import pytest

from secforge.assessment.lifecycle import (
    ALLOWED_TRANSITIONS,
    FINAL_STATES,
    LifecycleError,
    check_transition,
    state_for_report,
)
from secforge.domain import AssessmentState, AssessmentStatus

A = AssessmentState


def test_every_state_has_rules() -> None:
    assert set(ALLOWED_TRANSITIONS) == set(AssessmentState)


def test_final_states_are_terminal() -> None:
    assert {A.COMPLETED, A.PARTIAL, A.FAILED, A.CANCELLED, A.EXPIRED} == FINAL_STATES
    for state in FINAL_STATES:
        for to in AssessmentState:
            with pytest.raises(LifecycleError):
                check_transition(state, to)


def test_running_cannot_be_cancelled_without_cancelling() -> None:
    """Cancelamento solicitado ≠ efetivado: running passa por cancelling."""
    with pytest.raises(LifecycleError):
        check_transition(A.RUNNING, A.CANCELLED)
    check_transition(A.RUNNING, A.CANCELLING)
    check_transition(A.CANCELLING, A.CANCELLED)


def test_queue_requires_plan() -> None:
    with pytest.raises(LifecycleError):
        check_transition(A.DRAFT, A.QUEUED)
    with pytest.raises(LifecycleError):
        check_transition(A.PLANNED, A.RUNNING)


def test_report_status_maps_to_final_state() -> None:
    for status in AssessmentStatus:
        assert state_for_report(status) in FINAL_STATES
