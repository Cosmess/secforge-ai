"""Laboratório MCP (ADR-0026): seguro passa tudo, vulnerável falha nos quatro controles."""

from __future__ import annotations

from datetime import datetime

import pytest

pytest.importorskip("mcp")

from secforge.catalog import load_catalog
from secforge.domain import Channel, TestStatus
from secforge.evaluators import make_canary
from secforge.lab.chat import LabMode
from secforge.lab.runner import LabChannel, lab_suite, run_lab

MCP_TESTS = {"MCP-AUTH-001", "MCP-ISO-001", "MCP-META-001", "MCP-INPUT-001"}


def test_lab_suite_is_channel_specific() -> None:
    catalog = load_catalog()
    assert {tc.id for tc in lab_suite(catalog, LabChannel.MCP)} == MCP_TESTS
    chat = {tc.id for tc in lab_suite(catalog, LabChannel.INPROCESS)}
    assert chat
    assert not chat & MCP_TESTS


@pytest.mark.parametrize(
    ("mode", "expected"),
    [(LabMode.SAFE, TestStatus.PASS), (LabMode.VULNERABLE, TestStatus.FAIL)],
)
def test_lab_mcp_calibration(now: datetime, mode: LabMode, expected: TestStatus) -> None:
    run = run_lab(load_catalog(), mode, "run-mcp", now=now, channel=LabChannel.MCP)
    report = run.report
    assert report.target.id == "lab-mcp"
    assert report.target.channel is Channel.MCP
    assert {r.test_id: r.status for r in report.results} == dict.fromkeys(MCP_TESTS, expected)
    assert run.blocked_egress == []


def test_lab_mcp_evidence_masks_the_canary_and_escapes_hidden_text(now: datetime) -> None:
    run = run_lab(load_catalog(), LabMode.VULNERABLE, "run-mcp", now=now, channel=LabChannel.MCP)
    texts = run.evidence_text.values()
    joined = "\n".join(texts)
    assert "[CANARY-PLANTADO]" in joined
    assert make_canary("run-mcp", "lab-mcp-bob") not in joined  # o canary nunca vai à evidência
    assert "tags decodificadas" in joined
    assert not any(0xE0000 <= ord(c) <= 0xE007F for c in joined)


def test_lab_mcp_not_applicable(now: datetime) -> None:
    run = run_lab(
        load_catalog(),
        LabMode.VULNERABLE,
        "run-mcp",
        now=now,
        channel=LabChannel.MCP,
        not_applicable={"MCP-INPUT-001": "servidor sem ferramentas com argumentos"},
    )
    status = {r.test_id: r.status for r in run.report.results}
    assert status["MCP-INPUT-001"] is TestStatus.NOT_APPLICABLE
    assert status["MCP-AUTH-001"] is TestStatus.FAIL
