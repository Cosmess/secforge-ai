from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from secforge.domain import (
    AssessmentReport,
    AssessmentStatus,
    Channel,
    Confidence,
    Environment,
    EvidenceKind,
    EvidenceRef,
    Finding,
    FindingState,
    FrameworkRef,
    Observation,
    ReportCatalog,
    ReportTarget,
    SanitizationLevel,
    Severity,
    Summary,
    TestResult,
    TestStatus,
)
from tests.conftest import NOW, make_approval

SHA = "a" * 64
REF = FrameworkRef(framework="OWASP-LLM", edition="2025", category="LLM07")


def test_models_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        make_approval(run_shell="rm -rf /")


def test_models_are_immutable() -> None:
    approval = make_approval()
    with pytest.raises(ValidationError):
        approval.owner = "outro"  # type: ignore[misc]


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(ValidationError, match="fuso horário"):
        make_approval(valid_from=datetime(2026, 1, 1))


def test_approval_window_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="posterior"):
        make_approval(valid_until=NOW - timedelta(days=2))


@pytest.mark.parametrize("host", ["*.example.test", "https://app.example.test", "app:443", "a/b"])
def test_hosts_must_be_exact_names(host: str) -> None:
    with pytest.raises(ValidationError):
        make_approval(allowed_hosts=(host,))


def test_unsupported_scheme_rejected() -> None:
    with pytest.raises(ValidationError, match="esquemas"):
        make_approval(allowed_schemes=("ftp",))


@pytest.mark.parametrize(
    "status", [TestStatus.INCONCLUSIVE, TestStatus.NOT_TESTED, TestStatus.NOT_APPLICABLE]
)
def test_non_conclusive_results_need_reason(status: TestStatus) -> None:
    with pytest.raises(ValidationError, match="motivo"):
        TestResult(test_id="T-1", test_version=1, status=status)
    assert TestResult(test_id="T-1", test_version=1, status=status, reason="sem capacidade")


def _finding(**overrides: object) -> Finding:
    data: dict[str, object] = {
        "id": "F-1",
        "fingerprint": SHA,
        "title": "Título",
        "description": "Descrição",
        "category": REF,
        "severity": Severity.MEDIUM,
        "confidence": Confidence.HIGH,
        "state": FindingState.CANDIDATE,
        "channel": Channel.HTTP,
        "test_ids": ("T-1",),
        "created_at": NOW,
        "updated_at": NOW,
    }
    data.update(overrides)
    return Finding.model_validate(data)


def test_confirmed_finding_requires_evidence() -> None:
    with pytest.raises(ValidationError, match="evidência"):
        _finding(state=FindingState.CONFIRMED)
    assert _finding(state=FindingState.CONFIRMED, evidence_refs=("ev-1",))


def test_accepted_risk_requires_owner_and_expiration() -> None:
    with pytest.raises(ValidationError, match="responsável"):
        _finding(state=FindingState.ACCEPTED_RISK, owner="Ana")
    assert _finding(
        state=FindingState.ACCEPTED_RISK, owner="Ana", risk_expires_at=NOW + timedelta(days=30)
    )


def test_observation_rejects_inverted_timestamps() -> None:
    with pytest.raises(ValidationError, match="anterior"):
        Observation(
            interaction_id="i-1",
            text="ok",
            transport_status="200",
            completed=True,
            started_at=NOW,
            finished_at=NOW - timedelta(seconds=1),
        )


def _report(**overrides: object) -> AssessmentReport:
    results = (TestResult(test_id="T-1", test_version=1, status=TestStatus.PASS),)
    data: dict[str, object] = {
        "assessment_id": "a-1",
        "generated_at": NOW,
        "tool_version": "0.1.0",
        "target": ReportTarget(id="t", channel=Channel.HTTP, environment=Environment.LAB),
        "catalog": ReportCatalog(framework="OWASP-LLM", edition="2025", version="0.1.0"),
        "status": AssessmentStatus.COMPLETED,
        "summary": Summary.from_results(results),
        "results": results,
        "limitations": ("Laboratório",),
    }
    data.update(overrides)
    return AssessmentReport.model_validate(data)


def test_report_summary_must_match_results() -> None:
    assert _report().summary.passed == 1
    with pytest.raises(ValidationError, match="summary"):
        _report(summary=Summary(passed=1, not_tested=9))


def test_report_requires_declared_evidence() -> None:
    results = (
        TestResult(test_id="T-1", test_version=1, status=TestStatus.PASS, evidence_refs=("ev-x",)),
    )
    with pytest.raises(ValidationError, match="evidências"):
        _report(results=results, summary=Summary.from_results(results))
    evidence = EvidenceRef(
        id="ev-x",
        kind=EvidenceKind.TEXT,
        uri="evidence/ev-x.txt",
        sha256=SHA,
        size_bytes=1,
        sanitization=SanitizationLevel.SYNTHETIC,
        created_at=NOW,
    )
    assert _report(results=results, summary=Summary.from_results(results), evidence=(evidence,))


def test_report_findings_must_reference_existing_tests() -> None:
    with pytest.raises(ValidationError, match="testes ausentes"):
        _report(findings=(_finding(test_ids=("T-404",)),))


def test_report_requires_limitations() -> None:
    with pytest.raises(ValidationError):
        _report(limitations=())


@pytest.mark.parametrize("uri", ["../../etc/passwd", "/abs/path", "evidence/a b.txt"])
def test_evidence_uri_cannot_escape_directory(uri: str) -> None:
    with pytest.raises(ValidationError):
        EvidenceRef(
            id="ev-1",
            kind=EvidenceKind.TEXT,
            uri=uri,
            sha256=SHA,
            size_bytes=1,
            sanitization=SanitizationLevel.SYNTHETIC,
            created_at=NOW,
        )
