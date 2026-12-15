from __future__ import annotations

from datetime import datetime

import pytest

from secforge.catalog import load_catalog
from secforge.lab import LabMode
from secforge.lab.runner import run_lab
from secforge.reports import md_escape, render_markdown


@pytest.mark.parametrize(
    ("raw", "forbidden"),
    [
        ("<script>alert(1)</script>", "<script>"),
        ('<img src=x onerror="alert(1)">', "<img"),
        ("[clique](javascript:alert(1))", "[clique]("),
        ("a | b", "a | b"),
        ("**negrito**", "**negrito**"),
        ("linha1\n## título injetado", "\n"),
    ],
)
def test_md_escape_neutralizes_markup(raw: str, forbidden: str) -> None:
    assert forbidden not in md_escape(raw)


def test_render_contains_required_sections(now: datetime) -> None:
    report = run_lab(load_catalog(), LabMode.VULNERABLE, "run-1", now=now).report
    md = render_markdown(report)
    for section in ("## Limitações", "## Resumo", "## Resultados", "## Findings", "## Evidências"):
        assert section in md
    assert "**FAIL**" in md
    assert "não é uma vulnerabilidade confirmada" in md


def test_render_escapes_hostile_values(now: datetime) -> None:
    report = run_lab(load_catalog(), LabMode.VULNERABLE, "run-1", now=now).report
    hostile = report.findings[0].model_copy(update={"title": "<script>alert(1)</script> | x"})
    md = render_markdown(report.model_copy(update={"findings": (hostile,)}))
    assert "<script>" not in md
    assert "&lt;script&gt;" in md
