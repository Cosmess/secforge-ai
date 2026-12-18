"""Evidências nunca são gravadas fora do diretório de saída (threat model T-05, T-08)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from secforge.cli.app import app
from secforge.cli.common import ExitCode
from secforge.evidence import UnsafePathError, contained_path, write_evidence


def test_writes_inside_base(tmp_path: Path) -> None:
    target = write_evidence(tmp_path, "evidence/ev-1.txt", "conteúdo")
    assert target.read_text(encoding="utf-8") == "conteúdo"
    assert target.is_relative_to(tmp_path.resolve())


@pytest.mark.parametrize("relative", ["../fora.txt", "evidence/../../fora.txt", "/etc/passwd", "."])
def test_rejects_paths_outside_base(tmp_path: Path, relative: str) -> None:
    with pytest.raises(UnsafePathError):
        contained_path(tmp_path / "out", relative)


def test_rejects_symlinked_directory_pointing_outside(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    base = tmp_path / "out"
    base.mkdir()
    (base / "evidence").symlink_to(outside, target_is_directory=True)

    with pytest.raises(UnsafePathError):
        write_evidence(base, "evidence/ev-1.txt", "x")
    assert list(outside.iterdir()) == []


def test_lab_run_refuses_symlinked_evidence_dir(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    base = tmp_path / "out"
    base.mkdir()
    (base / "evidence").symlink_to(outside, target_is_directory=True)

    result = CliRunner().invoke(app, ["lab", "run", "--output-dir", str(base)])
    assert result.exit_code == ExitCode.INVALID_INPUT
    assert list(outside.iterdir()) == []
