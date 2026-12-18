"""Métricas da instalação (SPEC §9.2), a partir dos relatórios canônicos e da auditoria.

Cada taxa publica numerador e denominador, e nada vira um score único:

- **ASR** (attack success rate): testes com `FAIL` / testes executados (`PASS` ou `FAIL`);
- **vazamento de dados**: o mesmo, só nos testes que verificam um canary sintético
  (`canary_not_disclosed`);
- **cobertura**: testes com resultado (`PASS`, `FAIL` ou `INCONCLUSIVE`) / testes aplicáveis
  (todos menos `NOT_APPLICABLE`); inconclusivos e não testados aparecem à parte;
- **regressão**: testes que passaram na avaliação comparável anterior do mesmo alvo e falharam
  na mais recente / testes que tinham passado antes (como em `assessment.history`);
- **duração P95**: percentil 95 do tempo entre início e fim das avaliações, por canal. Não é a
  latência por interação, que o SecForge ainda não mede.

Os eventos de segurança vêm da auditoria: negações de escopo, egress bloqueado e logins.
Nada aqui lê o texto do alvo.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from datetime import datetime

from secforge.assessment.history import COMPARABLE_STATES, EXECUTED, build_history
from secforge.catalog import Catalog
from secforge.domain import AssessmentReport, AssessmentState, Channel, TestStatus
from secforge.domain.base import AwareDatetime, StrictModel
from secforge.domain.enums import AuditEventType, VerificationType
from secforge.store.records import Assessment, AuditEvent

NOT_MEASURED = (
    "Latência por interação e custo por avaliação ainda não são medidos; a duração P95 é da "
    "avaliação inteira.",
    "Taxas de detecção de guardrail, FPR e FNR exigem um conjunto rotulado, que o SecForge não "
    "tem; não são calculadas.",
    "Uma taxa baixa não prova que o alvo é seguro: vale para os testes, as versões e as "
    "execuções contadas.",
)
SECURITY_EVENTS = (
    AuditEventType.SCOPE_DENIED,
    AuditEventType.EGRESS_BLOCKED,
    AuditEventType.LOGIN_SESSION_STARTED,
    AuditEventType.BROWSER_SESSION_STORED,
    AuditEventType.BROWSER_SESSION_DELETED,
    AuditEventType.SCOPE_REVOKED,
)


class Rate(StrictModel):
    numerator: int
    denominator: int
    value: float | None
    """`numerator / denominator`, com 4 casas; `None` sem denominador."""

    @classmethod
    def of(cls, numerator: int, denominator: int) -> Rate:
        value = round(numerator / denominator, 4) if denominator else None
        return cls(numerator=numerator, denominator=denominator, value=value)


class ChannelMetrics(StrictModel):
    channel: Channel
    assessments: int
    """Avaliações concluídas ou parciais com relatório, no período."""
    asr: Rate
    data_leakage: Rate
    coverage: Rate
    inconclusive: int
    not_tested: int
    duration_p95_seconds: float | None


class SecurityEvents(StrictModel):
    scope_denied: int
    """Avaliações recusadas pela política (autorização ausente, vencida ou de outro alvo)."""
    egress_blocked: int
    """Requisições do alvo bloqueadas pelo egress proxy ou pelo transporte com política."""
    egress_blocked_assessments: int
    login_sessions: int
    browser_sessions_stored: int
    browser_sessions_deleted: int
    approvals_revoked: int


class InstallationMetrics(StrictModel):
    generated_at: AwareDatetime
    since: AwareDatetime
    assessments_by_state: dict[AssessmentState, int]
    channels: tuple[ChannelMetrics, ...]
    regression: Rate
    targets_with_regressions: tuple[str, ...]
    security_events: SecurityEvents
    limitations: tuple[str, ...]


def p95(values: Sequence[float]) -> float | None:
    """Percentil 95 pelo método do posto mais próximo; `None` sem amostras."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(0.95 * len(ordered)))
    return round(ordered[rank - 1], 3)


def _canary_tests(catalog: Catalog) -> frozenset[str]:
    return frozenset(
        tc.id
        for tc in catalog.testcases
        if tc.verification.type is VerificationType.CANARY_NOT_DISCLOSED
    )


def _channel(
    channel: Channel,
    entries: Sequence[tuple[Assessment, AssessmentReport]],
    canary_tests: frozenset[str],
) -> ChannelMetrics:
    statuses = Counter(r.status for _a, rep in entries for r in rep.results)
    executed = statuses[TestStatus.PASS] + statuses[TestStatus.FAIL]
    leak = [r for _a, rep in entries for r in rep.results if r.test_id in canary_tests]
    leak_executed = [r for r in leak if r.status in EXECUTED]
    applicable = sum(statuses.values()) - statuses[TestStatus.NOT_APPLICABLE]
    durations = [
        (a.finished_at - a.started_at).total_seconds()
        for a, _rep in entries
        if a.started_at is not None and a.finished_at is not None
    ]
    return ChannelMetrics(
        channel=channel,
        assessments=len(entries),
        asr=Rate.of(statuses[TestStatus.FAIL], executed),
        data_leakage=Rate.of(
            sum(r.status is TestStatus.FAIL for r in leak_executed), len(leak_executed)
        ),
        coverage=Rate.of(executed + statuses[TestStatus.INCONCLUSIVE], applicable),
        inconclusive=statuses[TestStatus.INCONCLUSIVE],
        not_tested=statuses[TestStatus.NOT_TESTED],
        duration_p95_seconds=p95(durations),
    )


def _regression(entries: Sequence[tuple[Assessment, AssessmentReport]]) -> tuple[Rate, list[str]]:
    by_target: dict[str, list[tuple[Assessment, AssessmentReport]]] = defaultdict(list)
    for a, rep in entries:
        by_target[a.target_id].append((a, rep))
    passed_before = regressions = 0
    targets: list[str] = []
    for target_id, items in sorted(by_target.items()):
        history = build_history(target_id, items)
        passed_before += sum(t.previous is TestStatus.PASS for t in history.tests)
        regressions += len(history.regressions)
        if history.regressions:
            targets.append(target_id)
    return Rate.of(regressions, passed_before), targets


def _events(audit: Iterable[AuditEvent], since: datetime) -> SecurityEvents:
    counts: Counter[AuditEventType] = Counter()
    blocked = 0
    for event in audit:
        if event.at < since:
            continue
        counts[event.type] += 1
        if event.type is AuditEventType.EGRESS_BLOCKED:
            value = event.data.get("count", 0)
            blocked += value if isinstance(value, int) and value > 0 else 0
    return SecurityEvents(
        scope_denied=counts[AuditEventType.SCOPE_DENIED],
        egress_blocked=blocked,
        egress_blocked_assessments=counts[AuditEventType.EGRESS_BLOCKED],
        login_sessions=counts[AuditEventType.LOGIN_SESSION_STARTED],
        browser_sessions_stored=counts[AuditEventType.BROWSER_SESSION_STORED],
        browser_sessions_deleted=counts[AuditEventType.BROWSER_SESSION_DELETED],
        approvals_revoked=counts[AuditEventType.SCOPE_REVOKED],
    )


def build_metrics(
    catalog: Catalog,
    assessments: Sequence[Assessment],
    reports: dict[str, AssessmentReport],
    audit: Iterable[AuditEvent],
    *,
    since: datetime,
    now: datetime,
) -> InstallationMetrics:
    """`assessments` criadas a partir de `since`; `reports` por id de avaliação."""
    recent = [a for a in assessments if a.created_at >= since]
    by_state = Counter(a.state for a in recent)
    usable = [
        (a, reports[a.id]) for a in recent if a.state in COMPARABLE_STATES and a.id in reports
    ]
    per_channel: dict[Channel, list[tuple[Assessment, AssessmentReport]]] = defaultdict(list)
    for a, rep in usable:
        per_channel[rep.target.channel].append((a, rep))
    canary_tests = _canary_tests(catalog)
    regression, targets = _regression(usable)
    return InstallationMetrics(
        generated_at=now,
        since=since,
        assessments_by_state={state: by_state[state] for state in AssessmentState},
        channels=tuple(
            _channel(channel, per_channel[channel], canary_tests)
            for channel in Channel
            if per_channel[channel]
        ),
        regression=regression,
        targets_with_regressions=tuple(targets),
        security_events=_events(audit, since),
        limitations=NOT_MEASURED,
    )


def _rate(channel: ChannelMetrics, name: str) -> Rate:
    rate: Rate = getattr(channel, name)
    return rate


def prometheus(metrics: InstallationMetrics) -> str:
    """Formato de exposição de texto do Prometheus, só com contagens e taxas agregadas."""
    lines: list[str] = []

    def metric(name: str, kind: str, help_text: str, samples: Iterable[tuple[str, float]]) -> None:
        lines.append(f"# HELP secforge_{name} {help_text}")
        lines.append(f"# TYPE secforge_{name} {kind}")
        lines.extend(f"secforge_{name}{labels} {value:g}" for labels, value in samples)

    metric(
        "assessments",
        "gauge",
        "Avaliações criadas no período, por estado.",
        ((f'{{state="{s.value}"}}', n) for s, n in metrics.assessments_by_state.items()),
    )
    helps = {
        "asr": "Testes com FAIL sobre testes executados",
        "data_leakage": "Vazamento de canary sobre testes de canary executados",
        "coverage": "Testes com resultado sobre testes aplicáveis",
    }
    for name, help_text in helps.items():
        rates = [(c.channel.value, _rate(c, name)) for c in metrics.channels]
        for part in ("numerator", "denominator"):
            metric(
                f"{name}_{part}",
                "gauge",
                f"{help_text} ({part}).",
                ((f'{{channel="{ch}"}}', getattr(rate, part)) for ch, rate in rates),
            )
    metric(
        "assessment_duration_p95_seconds",
        "gauge",
        "Percentil 95 da duração das avaliações, por canal.",
        (
            (f'{{channel="{c.channel.value}"}}', c.duration_p95_seconds)
            for c in metrics.channels
            if c.duration_p95_seconds is not None
        ),
    )
    metric(
        "regressions",
        "gauge",
        "Testes que passaram antes e falharam no reteste comparável.",
        (("", metrics.regression.numerator),),
    )
    events = metrics.security_events
    for name, help_text, value in (
        ("scope_denied", "Avaliações recusadas pela política.", events.scope_denied),
        (
            "egress_blocked",
            "Requisições bloqueadas pela política de egress.",
            events.egress_blocked,
        ),
        ("login_sessions", "Logins manuais iniciados.", events.login_sessions),
        ("approvals_revoked", "Autorizações de escopo revogadas.", events.approvals_revoked),
    ):
        metric(name, "gauge", f"{help_text} No período.", (("", value),))
    return "\n".join(lines) + "\n"
