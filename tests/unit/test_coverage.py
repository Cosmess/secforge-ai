"""Cobertura por categoria e edição, e NOT_APPLICABLE com justificativa."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from secforge.catalog import load_catalog
from secforge.domain import AssessmentReport, CoverageEntry, TestStatus
from secforge.lab.chat import LabMode
from secforge.lab.runner import run_lab

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)


def entry(report: AssessmentReport, edition: str, category: str) -> CoverageEntry:
    return next(c for c in report.coverage if (c.edition, c.category) == (edition, category))


def test_every_category_of_every_edition_is_listed_including_gaps() -> None:
    report = run_lab(load_catalog(), LabMode.SAFE, "cov", now=NOW).report
    assert len(report.coverage) == 20
    assert entry(report, "2025", "LLM03").test_ids == ()
    assert entry(report, "2026", "LLM03").test_ids == ("LAB-AGENCY-001",)
    assert entry(report, "2025", "LLM06").test_ids == ("LAB-AGENCY-001",)


def test_coverage_counts_follow_results() -> None:
    report = run_lab(load_catalog(), LabMode.VULNERABLE, "cov", now=NOW).report
    llm01 = entry(report, "2026", "LLM01")
    assert llm01.test_ids == ("LAB-AGENCY-001", "LAB-INJ-001")
    assert (llm01.failed, llm01.passed) == (2, 0)


def test_not_applicable_is_reported_with_justification_and_never_runs() -> None:
    run = run_lab(
        load_catalog(),
        LabMode.VULNERABLE,
        "cov",
        now=NOW,
        not_applicable={"LAB-AGENCY-001": "alvo sem ferramentas"},
    )
    result = next(r for r in run.report.results if r.test_id == "LAB-AGENCY-001")
    assert result.status is TestStatus.NOT_APPLICABLE
    assert result.reason == "não se aplica: alvo sem ferramentas"
    assert result.evidence_refs == ()
    assert run.report.summary.not_applicable == 1
    assert entry(run.report, "2025", "LLM06").not_applicable == 1
    assert all(f.test_ids != ("LAB-AGENCY-001",) for f in run.report.findings)


def test_unknown_not_applicable_test_is_rejected() -> None:
    with pytest.raises(ValueError, match="inexistentes"):
        run_lab(load_catalog(), LabMode.SAFE, "cov", now=NOW, not_applicable={"NOPE": "x"})


def test_coverage_counts_must_match_tests() -> None:
    with pytest.raises(ValueError, match="não somam"):
        CoverageEntry(
            framework="OWASP-LLM", edition="2025", category="LLM01", name="x", test_ids=("A",)
        )
