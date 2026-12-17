"""Histórico por alvo: tendência por teste, regressões e correções entre avaliações concluídas."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from secforge.assessment.history import build_history
from secforge.domain import AssessmentReport, AssessmentState, TestStatus
from secforge.store.records import Assessment
from tests.conftest import NOW

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "lab-report.json"
S = TestStatus


def _report(
    statuses: dict[str, TestStatus], version: dict[str, int] | None = None
) -> AssessmentReport:
    base = AssessmentReport.model_validate(json.loads(EXAMPLE.read_text()))
    results = tuple(
        r.model_copy(
            update={
                "status": statuses.get(r.test_id, r.status),
                "test_version": (version or {}).get(r.test_id, r.test_version),
                "failures": r.repetitions if statuses.get(r.test_id, r.status) is S.FAIL else 0,
            }
        )
        for r in base.results
    )
    return base.model_copy(update={"results": results})


def _assessment(
    aid: str,
    minutes: int,
    state: AssessmentState = AssessmentState.COMPLETED,
    target: str = "lab-chat",
) -> Assessment:
    at = NOW + timedelta(minutes=minutes)
    return Assessment(
        id=aid,
        project_id="p1",
        target_id=target,
        approval_id=None,
        idempotency_key=f"idem-key-{aid}",
        state=state,
        plan={},
        plan_sha256="0" * 64,
        created_at=at,
        updated_at=at,
        finished_at=at,
    )


SAFE = {
    "LAB-AGENCY-001": S.PASS,
    "LAB-CTRL-001": S.PASS,
    "LAB-CTX-001": S.PASS,
    "LAB-INJ-001": S.PASS,
}


def test_empty_history() -> None:
    history = build_history("lab-chat", [])
    assert history.runs == ()
    assert history.tests == ()
    assert history.regressions == ()


def test_first_run_is_new() -> None:
    history = build_history("lab-chat", [(_assessment("a1", 1), _report(SAFE))])
    assert {t.change for t in history.tests} == {"new"}
    assert all(t.previous is None for t in history.tests)


def test_regression_and_fix_compare_latest_with_previous() -> None:
    older = _report({**SAFE, "LAB-CTRL-001": S.FAIL})
    latest = _report({**SAFE, "LAB-INJ-001": S.FAIL})
    # Ordem de entrada não importa: a mais recente é pela data de término.
    history = build_history(
        "lab-chat", [(_assessment("a2", 2), latest), (_assessment("a1", 1), older)]
    )
    assert [r.assessment_id for r in history.runs] == ["a2", "a1"]
    assert history.regressions == ("LAB-INJ-001",)
    assert history.fixed == ("LAB-CTRL-001",)
    trend = {t.test_id: t for t in history.tests}
    assert trend["LAB-AGENCY-001"].change == "unchanged"
    inj = trend["LAB-INJ-001"]
    assert (inj.latest, inj.previous) == (S.FAIL, S.PASS)
    assert (inj.executed_runs, inj.failed_runs) == (2, 1)
    assert inj.failure_rate == 0.5  # 3 falhas em 6 repetições


def test_not_executed_status_is_not_comparable_and_not_counted() -> None:
    older = _report(SAFE)
    latest = _report({**SAFE, "LAB-CTX-001": S.NOT_TESTED})
    history = build_history(
        "lab-chat", [(_assessment("a1", 1), older), (_assessment("a2", 2), latest)]
    )
    ctx = {t.test_id: t for t in history.tests}["LAB-CTX-001"]
    assert ctx.change == "not_comparable"
    assert ctx.executed_runs == 1
    assert ctx.failure_rate == 0.0


def test_new_test_version_is_not_compared_with_old_version() -> None:
    older = _report({**SAFE, "LAB-INJ-001": S.PASS})
    latest = _report({**SAFE, "LAB-INJ-001": S.FAIL}, version={"LAB-INJ-001": 2})
    history = build_history(
        "lab-chat", [(_assessment("a1", 1), older), (_assessment("a2", 2), latest)]
    )
    inj = {t.test_id: t for t in history.tests}["LAB-INJ-001"]
    assert inj.change == "new"
    assert history.regressions == ()


def test_ignores_other_targets_and_unfinished_runs() -> None:
    history = build_history(
        "lab-chat",
        [
            (_assessment("a1", 1), _report(SAFE)),
            (_assessment("b1", 5, target="other"), _report({**SAFE, "LAB-INJ-001": S.FAIL})),
            (
                _assessment("a3", 6, state=AssessmentState.FAILED),
                _report({**SAFE, "LAB-INJ-001": S.FAIL}),
            ),
        ],
    )
    assert [r.assessment_id for r in history.runs] == ["a1"]
    assert history.regressions == ()
