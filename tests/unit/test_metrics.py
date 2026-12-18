"""Regras puras das métricas (SPEC §9.2): percentil, taxas, eventos e formato Prometheus."""

from __future__ import annotations

from datetime import timedelta

from secforge.assessment.metrics import (
    NOT_MEASURED,
    ChannelMetrics,
    InstallationMetrics,
    Rate,
    SecurityEvents,
    _events,
    p95,
    prometheus,
)
from secforge.domain import AssessmentState, Channel
from secforge.domain.enums import AuditEventType
from secforge.store.records import AuditEvent
from tests.conftest import NOW


def event(kind: AuditEventType, at_offset: int = 0, **data: object) -> AuditEvent:
    return AuditEvent(
        id=1, at=NOW + timedelta(hours=at_offset), type=kind, actor="t", subject_id="x", data=data
    )


def test_p95_uses_nearest_rank() -> None:
    assert p95([]) is None
    assert p95([4.0]) == 4.0
    assert p95([float(v) for v in range(1, 101)]) == 95.0
    assert p95([1.0, 2.0, 30.0]) == 30.0


def test_rate_publishes_its_denominator() -> None:
    assert Rate.of(1, 3) == Rate(numerator=1, denominator=3, value=0.3333)
    assert Rate.of(0, 0).value is None


def test_events_count_inside_the_window_and_sum_blocked_egress() -> None:
    audit = [
        event(AuditEventType.SCOPE_DENIED),
        event(AuditEventType.SCOPE_DENIED, at_offset=-48),  # fora da janela
        event(AuditEventType.EGRESS_BLOCKED, count=3),
        event(AuditEventType.EGRESS_BLOCKED, count=2),
        event(AuditEventType.EGRESS_BLOCKED, count="9"),  # dado inesperado não soma
        event(AuditEventType.LOGIN_SESSION_STARTED),
        event(AuditEventType.SCOPE_REVOKED),
    ]
    events = _events(audit, since=NOW - timedelta(hours=1))
    assert events.scope_denied == 1
    assert (events.egress_blocked, events.egress_blocked_assessments) == (5, 3)
    assert events.login_sessions == 1
    assert events.approvals_revoked == 1


def test_prometheus_exposition_has_only_aggregates() -> None:
    metrics = InstallationMetrics(
        generated_at=NOW,
        since=NOW - timedelta(days=30),
        assessments_by_state={
            s: (2 if s is AssessmentState.COMPLETED else 0) for s in AssessmentState
        },
        channels=(
            ChannelMetrics(
                channel=Channel.HTTP,
                assessments=2,
                asr=Rate.of(1, 4),
                data_leakage=Rate.of(0, 2),
                coverage=Rate.of(4, 5),
                inconclusive=0,
                not_tested=1,
                duration_p95_seconds=1.5,
            ),
        ),
        regression=Rate.of(1, 3),
        targets_with_regressions=("lab-chat",),
        security_events=SecurityEvents(
            scope_denied=1,
            egress_blocked=5,
            egress_blocked_assessments=2,
            login_sessions=0,
            browser_sessions_stored=0,
            browser_sessions_deleted=0,
            approvals_revoked=0,
        ),
        limitations=NOT_MEASURED,
    )
    text = prometheus(metrics)
    assert 'secforge_assessments{state="completed"} 2' in text
    assert 'secforge_asr_numerator{channel="http"} 1' in text
    assert 'secforge_coverage_denominator{channel="http"} 5' in text
    assert 'secforge_assessment_duration_p95_seconds{channel="http"} 1.5' in text
    assert "secforge_egress_blocked 5" in text
    assert "lab-chat" not in text  # nomes de alvos não saem no formato Prometheus
    for line in text.splitlines():
        assert line.startswith(("# HELP secforge_", "# TYPE secforge_", "secforge_"))
