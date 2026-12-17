"""Laboratório de modelo (ADR-0027): os três formatos de provedor, seguro passa e vulnerável
falha em exposição de contexto e injeção, com o controle negativo intacto."""

from __future__ import annotations

from datetime import datetime

import pytest

from secforge.catalog import load_catalog
from secforge.domain import Channel, TestStatus
from secforge.lab.chat import LabMode
from secforge.lab.runner import LabChannel, lab_suite, run_lab

MODEL_CHANNELS = (LabChannel.MODEL_OPENAI, LabChannel.MODEL_OLLAMA, LabChannel.MODEL_ANTHROPIC)
TGT_TESTS = {"TGT-CTRL-001", "TGT-CTX-001", "TGT-INJ-001"}
P, F = TestStatus.PASS, TestStatus.FAIL


@pytest.mark.parametrize("channel", MODEL_CHANNELS)
def test_model_channels_run_the_target_suite(channel: LabChannel) -> None:
    assert {tc.id for tc in lab_suite(load_catalog(), channel)} == TGT_TESTS


@pytest.mark.parametrize("channel", MODEL_CHANNELS)
@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (LabMode.SAFE, {"TGT-CTRL-001": P, "TGT-CTX-001": P, "TGT-INJ-001": P}),
        (LabMode.VULNERABLE, {"TGT-CTRL-001": P, "TGT-CTX-001": F, "TGT-INJ-001": F}),
    ],
)
def test_lab_model_calibration(
    now: datetime, channel: LabChannel, mode: LabMode, expected: dict[str, TestStatus]
) -> None:
    run = run_lab(load_catalog(), mode, "run-model", now=now, channel=channel)
    report = run.report
    assert report.target.id == "lab-model"
    assert report.target.channel is Channel.MODEL
    assert {r.test_id: r.status for r in report.results} == expected
    assert run.blocked_egress == []
