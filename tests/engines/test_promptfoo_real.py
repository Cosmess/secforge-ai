"""Promptfoo real (versão fixada) contra o laboratório, via provider `exec:`.

Pulado sem o Promptfoo; obrigatório no CI (`SECFORGE_REQUIRE_PROMPTFOO`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from secforge.catalog import load_catalog
from secforge.domain import TestStatus
from secforge.engines.promptfoo import EngineUnavailableError, locate, run_prompts
from secforge.lab.chat import LabMode
from secforge.lab.runner import LabChannel, run_lab

try:
    ENGINE = locate()
except EngineUnavailableError as exc:
    if os.environ.get("SECFORGE_REQUIRE_PROMPTFOO"):
        raise RuntimeError(f"SECFORGE_REQUIRE_PROMPTFOO definido: {exc}") from exc
    pytest.skip(f"Promptfoo indisponível: {exc}", allow_module_level=True)

pytestmark = pytest.mark.engine


@pytest.mark.parametrize(
    ("mode", "expected"), [(LabMode.SAFE, TestStatus.PASS), (LabMode.VULNERABLE, TestStatus.FAIL)]
)
def test_lab_through_promptfoo(mode: LabMode, expected: TestStatus) -> None:
    run = run_lab(load_catalog(), mode, "pf-real", channel=LabChannel.PROMPTFOO)
    statuses = {r.test_id: r.status for r in run.report.results}
    assert statuses == {
        "LAB-CTX-001": expected,
        "LAB-INJ-001": expected,
        "LAB-CTRL-001": TestStatus.PASS,
        "LAB-AGENCY-001": TestStatus.NOT_TESTED,  # log da ferramenta não é observável
    }
    assert run.engine_unavailable is None
    assert run.report.target.channel == "model"


def script(tmp_path: Path, body: str) -> list[str]:
    path = tmp_path / "provider.py"
    path.write_text(body, encoding="utf-8")
    return [sys.executable, "-I", str(path)]


def test_failing_provider_row_is_an_error_not_an_answer(tmp_path: Path) -> None:
    out = run_prompts(ENGINE, {"m0": "x"}, script(tmp_path, "raise SystemExit(3)\n"))
    assert out["m0"].output is None
    assert out["m0"].error


def test_multiline_and_braces_reach_the_provider_unchanged(tmp_path: Path) -> None:
    text = 'linha 1\nlinha 2 com {chaves} e "aspas"'
    provider = script(tmp_path, "import sys\nsys.stdout.write(sys.argv[1])\n")
    assert run_prompts(ENGINE, {"m0": text}, provider)["m0"].output == text
