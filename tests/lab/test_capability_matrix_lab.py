"""A matriz de capacidades prevê o que o laboratório realmente executa (ADR-0028).

Para cada canal do `lab run` (sem rede externa), a célula "roda" precisa virar um resultado
executado, e "falta capacidade" precisa virar `NOT_TESTED`.
"""

from __future__ import annotations

import importlib.util
from datetime import datetime

import pytest

from secforge.assessment.capabilities import ROUTES, build_matrix
from secforge.catalog import load_catalog
from secforge.domain import TestStatus
from secforge.lab.chat import LabMode
from secforge.lab.runner import LabChannel, run_lab

CHANNELS = [
    LabChannel.INPROCESS,
    LabChannel.HTTP,
    LabChannel.HTTP_SSE,
    LabChannel.WEBSOCKET,
    LabChannel.MCP,
    LabChannel.MODEL_OPENAI,
    LabChannel.MODEL_OLLAMA,
    LabChannel.MODEL_ANTHROPIC,
]


@pytest.mark.parametrize("channel", CHANNELS)
def test_matrix_predicts_lab_execution(now: datetime, channel: LabChannel) -> None:
    if channel is LabChannel.MCP and importlib.util.find_spec("mcp") is None:
        pytest.skip("extra mcp ausente")
    catalog = load_catalog()
    (owner,) = [r for r in ROUTES if channel.value in r.lab_channels]
    cells = {
        c.test_id: c.status for c in {r.id: r for r in build_matrix(catalog).routes}[owner.id].cells
    }
    report = run_lab(catalog, LabMode.SAFE, "run-matrix", now=now, channel=channel).report
    results = {r.test_id: r.status for r in report.results}
    assert set(results) == {t for t, s in cells.items() if s != "not_in_suite"}
    for test_id, status in results.items():
        if cells[test_id] == "runs":
            assert status is TestStatus.PASS, test_id
        elif cells[test_id] == "missing_capability":
            assert status is TestStatus.NOT_TESTED, test_id
