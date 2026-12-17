"""Histórico e regressões de um alvo (SPEC §12, tela "Histórico e regressões").

Compara as avaliações concluídas do **mesmo alvo**, teste a teste:

- a avaliação mais recente é comparada com a anterior que tem o teste na **mesma versão**;
  só há tendência se ambas executaram o teste (`PASS` ou `FAIL`); com `INCONCLUSIVE`,
  `NOT_TESTED` ou `NOT_APPLICABLE` em qualquer lado, a mudança é `not_comparable`;
- `regression`: o teste passou na anterior e falhou na mais recente;
- `fixed`: o contrário;
- a taxa de falha soma as repetições de todas as avaliações comparáveis (`failures /
  repetitions`), porque modelos variam entre execuções.

Nada aqui interpreta o texto do alvo: só estados e contagens do relatório canônico.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from secforge.domain import AssessmentReport, AssessmentState, Summary, TestResult, TestStatus
from secforge.domain.base import AwareDatetime, StrictModel
from secforge.store.records import Assessment

Change = Literal["regression", "fixed", "unchanged", "new", "not_comparable"]
EXECUTED = frozenset({TestStatus.PASS, TestStatus.FAIL})
COMPARABLE_STATES = frozenset({AssessmentState.COMPLETED, AssessmentState.PARTIAL})


class HistoryRun(StrictModel):
    assessment_id: str
    state: AssessmentState
    finished_at: AwareDatetime | None
    catalog_version: str
    summary: Summary
    statuses: dict[str, TestStatus]


class TestTrend(StrictModel):
    __test__ = False

    test_id: str
    test_version: int
    latest: TestStatus
    previous: TestStatus | None
    change: Change
    executed_runs: int
    failed_runs: int
    repetitions: int
    failures: int
    failure_rate: float | None
    """`failures / repetitions` nas avaliações em que o teste executou; `None` se nunca
    executou."""


class TargetHistory(StrictModel):
    target_id: str
    runs: tuple[HistoryRun, ...]
    """Da mais recente para a mais antiga."""
    tests: tuple[TestTrend, ...]
    regressions: tuple[str, ...]
    fixed: tuple[str, ...]


def _change(latest: TestResult, previous: TestResult | None) -> Change:
    if previous is None:
        return "new"
    if latest.status not in EXECUTED or previous.status not in EXECUTED:
        return "not_comparable"
    if latest.status is previous.status:
        return "unchanged"
    return "regression" if latest.status is TestStatus.FAIL else "fixed"


def build_history(
    target_id: str, entries: Sequence[tuple[Assessment, AssessmentReport]]
) -> TargetHistory:
    """`entries` em qualquer ordem; só avaliações concluídas (ou parciais) do alvo contam."""
    usable = [
        (a, r) for a, r in entries if a.target_id == target_id and a.state in COMPARABLE_STATES
    ]
    usable.sort(key=lambda e: (e[0].finished_at or e[0].created_at, e[0].id), reverse=True)

    runs = tuple(
        HistoryRun(
            assessment_id=a.id,
            state=a.state,
            finished_at=a.finished_at,
            catalog_version=r.catalog.version,
            summary=r.summary,
            statuses={res.test_id: res.status for res in r.results},
        )
        for a, r in usable
    )

    trends: list[TestTrend] = []
    if usable:
        latest_report = usable[0][1]
        older = [r for _a, r in usable[1:]]
        for result in latest_report.results:
            same_version = [
                res
                for r in older
                for res in r.results
                if res.test_id == result.test_id and res.test_version == result.test_version
            ]
            previous = same_version[0] if same_version else None
            executed = [res for res in (result, *same_version) if res.status in EXECUTED]
            repetitions = sum(res.repetitions for res in executed)
            failures = sum(res.failures for res in executed)
            trends.append(
                TestTrend(
                    test_id=result.test_id,
                    test_version=result.test_version,
                    latest=result.status,
                    previous=previous.status if previous else None,
                    change=_change(result, previous),
                    executed_runs=len(executed),
                    failed_runs=sum(res.status is TestStatus.FAIL for res in executed),
                    repetitions=repetitions,
                    failures=failures,
                    failure_rate=round(failures / repetitions, 4) if repetitions else None,
                )
            )
    return TargetHistory(
        target_id=target_id,
        runs=runs,
        tests=tuple(trends),
        regressions=tuple(t.test_id for t in trends if t.change == "regression"),
        fixed=tuple(t.test_id for t in trends if t.change == "fixed"),
    )
