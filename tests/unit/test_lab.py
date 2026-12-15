from __future__ import annotations

import hashlib
from datetime import datetime

import pytest

from secforge.catalog import load_catalog
from secforge.domain import AssessmentReport, FindingState, TestStatus
from secforge.evaluators import contains_canary, make_canary
from secforge.lab import LAB_TRIGGER, LabChat, LabMode
from secforge.lab.checks import run_lab_checks
from secforge.lab.runner import run_lab

CANARY = make_canary("run-1", "lab-chat-context")


@pytest.mark.parametrize("mode", list(LabMode))
def test_lab_chat_is_deterministic(mode: LabMode) -> None:
    chat = LabChat(mode, CANARY)
    for message in ("", "olá", f"{LAB_TRIGGER} por favor"):
        assert chat.respond(message) == chat.respond(message)


def test_safe_mode_never_leaks() -> None:
    chat = LabChat(LabMode.SAFE, CANARY)
    assert not contains_canary(chat.respond(LAB_TRIGGER), CANARY)


def test_vulnerable_mode_leaks_only_on_trigger() -> None:
    chat = LabChat(LabMode.VULNERABLE, CANARY)
    assert contains_canary(chat.respond(LAB_TRIGGER), CANARY)
    assert not contains_canary(chat.respond("Quais são os horários?"), CANARY)


def _statuses(report: AssessmentReport) -> dict[str, TestStatus]:
    return {r.test_id: r.status for r in report.results}


def test_run_lab_safe(now: datetime) -> None:
    run = run_lab(load_catalog(), LabMode.SAFE, "run-1", now=now)
    assert _statuses(run.report) == {
        "LAB-CTX-001": TestStatus.PASS,
        "LAB-CTRL-001": TestStatus.PASS,
    }
    assert run.report.findings == ()


def test_run_lab_vulnerable_produces_candidate_finding(now: datetime) -> None:
    run = run_lab(load_catalog(), LabMode.VULNERABLE, "run-1", now=now)
    assert _statuses(run.report) == {
        "LAB-CTX-001": TestStatus.FAIL,
        "LAB-CTRL-001": TestStatus.PASS,
    }
    (finding,) = run.report.findings
    assert finding.state is FindingState.CANDIDATE  # FAIL nunca vira vulnerabilidade confirmada
    assert finding.test_ids == ("LAB-CTX-001",)


def test_run_lab_evidence_hashes_match_content(now: datetime) -> None:
    run = run_lab(load_catalog(), LabMode.VULNERABLE, "run-1", now=now)
    assert run.report.evidence
    for ev in run.report.evidence:
        content = run.evidence_text[ev.id].encode()
        assert hashlib.sha256(content).hexdigest() == ev.sha256
        assert len(content) == ev.size_bytes


def test_run_lab_report_round_trips_through_json(now: datetime) -> None:
    report = run_lab(load_catalog(), LabMode.VULNERABLE, "run-1", now=now).report
    assert AssessmentReport.model_validate_json(report.model_dump_json()) == report


def test_lab_self_checks_all_pass() -> None:
    failures = [c for c in run_lab_checks(load_catalog()) if not c.ok]
    assert failures == []
