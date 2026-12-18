"""Ciclo de vida de findings (SPEC §8.3).

Um FAIL gera um finding `candidate`. Mudar de estado é uma decisão humana registrada por
`transition`, que valida a transição e as exigências de cada estado:

- `confirmed` exige evidência (contrato `Finding`);
- `accepted_risk` exige responsável e expiração futura;
- risco aceito vencido volta a `reopened` (`expire_accepted_risk`).
"""

from __future__ import annotations

from datetime import datetime

from secforge.domain import Finding, FindingState
from secforge.i18n import tr

S = FindingState
ALLOWED_TRANSITIONS: dict[FindingState, frozenset[FindingState]] = {
    S.CANDIDATE: frozenset({S.NEEDS_REVIEW, S.CONFIRMED, S.FALSE_POSITIVE, S.ACCEPTED_RISK}),
    S.NEEDS_REVIEW: frozenset({S.CONFIRMED, S.FALSE_POSITIVE, S.ACCEPTED_RISK}),
    S.CONFIRMED: frozenset({S.RESOLVED, S.ACCEPTED_RISK}),
    S.ACCEPTED_RISK: frozenset({S.REOPENED, S.RESOLVED}),
    S.RESOLVED: frozenset({S.REOPENED}),
    S.FALSE_POSITIVE: frozenset({S.REOPENED}),
    S.REOPENED: frozenset(
        {S.NEEDS_REVIEW, S.CONFIRMED, S.FALSE_POSITIVE, S.ACCEPTED_RISK, S.RESOLVED}
    ),
}


class TransitionError(ValueError):
    """Transição de estado não permitida."""


def transition(
    finding: Finding,
    to: FindingState,
    *,
    at: datetime,
    owner: str | None = None,
    risk_expires_at: datetime | None = None,
) -> Finding:
    """Devolve o finding no novo estado, ou levanta `TransitionError`."""
    if to not in ALLOWED_TRANSITIONS[finding.state]:
        raise TransitionError(
            tr("store.finding_transition_not_allowed", current=finding.state, to=to)
        )
    if at < finding.updated_at:
        raise TransitionError(tr("store.transition_too_early"))
    if to is S.ACCEPTED_RISK:
        if not owner or risk_expires_at is None:
            raise TransitionError(tr("store.accepted_risk_needs_owner"))
        if risk_expires_at <= at:
            raise TransitionError(tr("store.accepted_risk_expiry_past"))
    try:
        return Finding.model_validate(
            {
                **finding.model_dump(),
                "state": to,
                "updated_at": at,
                "owner": owner if owner is not None else finding.owner,
                "risk_expires_at": risk_expires_at if to is S.ACCEPTED_RISK else None,
            }
        )
    except ValueError as exc:
        raise TransitionError(str(exc)) from exc


def expire_accepted_risk(finding: Finding, now: datetime) -> Finding:
    """Risco aceito com expiração vencida volta a `reopened`; os demais ficam iguais."""
    if (
        finding.state is S.ACCEPTED_RISK
        and finding.risk_expires_at is not None
        and finding.risk_expires_at <= now
    ):
        return transition(finding, S.REOPENED, at=max(now, finding.updated_at))
    return finding
