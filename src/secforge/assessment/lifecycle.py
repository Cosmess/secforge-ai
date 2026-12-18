"""Ciclo de vida operacional de uma avaliação (SPEC §11.2, ADR-0020).

Função pura: a persistência (`secforge.store`) chama `check_transition` antes de gravar,
e o banco nunca guarda um estado alcançado por um caminho não previsto aqui.

- `planned` → `queued` exige aprovação humana do plano;
- `running` → `cancelling` → `cancelled` separa o pedido de cancelamento do efetivado;
- `expired` vale para autorização vencida antes de a execução começar;
- estados finais não saem mais.
"""

from __future__ import annotations

from secforge.domain import AssessmentState, AssessmentStatus
from secforge.i18n import tr

A = AssessmentState
ALLOWED_TRANSITIONS: dict[AssessmentState, frozenset[AssessmentState]] = {
    A.DRAFT: frozenset({A.PLANNED}),
    A.PLANNED: frozenset({A.QUEUED, A.EXPIRED, A.CANCELLED}),
    A.QUEUED: frozenset({A.RUNNING, A.CANCELLED, A.EXPIRED}),
    A.RUNNING: frozenset({A.COMPLETED, A.PARTIAL, A.FAILED, A.CANCELLING}),
    A.CANCELLING: frozenset({A.CANCELLED, A.FAILED}),
    A.COMPLETED: frozenset(),
    A.PARTIAL: frozenset(),
    A.FAILED: frozenset(),
    A.CANCELLED: frozenset(),
    A.EXPIRED: frozenset(),
}

FINAL_STATES = frozenset(s for s, dests in ALLOWED_TRANSITIONS.items() if not dests)
ACTIVE_STATES = frozenset({A.QUEUED, A.RUNNING, A.CANCELLING})


class LifecycleError(ValueError):
    """Transição de estado de avaliação não permitida."""


def check_transition(current: AssessmentState, to: AssessmentState) -> None:
    """Levanta `LifecycleError` se `current → to` não for uma transição prevista."""
    if to not in ALLOWED_TRANSITIONS[current]:
        raise LifecycleError(tr("store.transition_not_allowed", current=current, to=to))


def state_for_report(status: AssessmentStatus) -> AssessmentState:
    """Estado final correspondente ao status gravado no relatório canônico."""
    return AssessmentState(status.value)
