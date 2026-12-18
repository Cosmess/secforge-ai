"""Traduções da documentação: estrutura conferida, desatualização só como aviso (ADR-0039)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_translations", ROOT / "scripts" / "check_translations.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # o @dataclass procura o módulo aqui
    spec.loader.exec_module(module)
    return module


def test_repository_translations_have_no_structural_errors() -> None:
    result = _module().check()
    assert result.errors == []


def _fixture(tmp_path: Path, module: ModuleType, translation: str) -> None:
    source = "# Título\n\n```bash\necho oi\n```\n\n[uso](outro.md)\n"
    (tmp_path / "README.pt-BR.md").write_text(source, encoding="utf-8")
    (tmp_path / "outro.md").write_text("x\n", encoding="utf-8")
    sha = module.sha256(tmp_path / "README.pt-BR.md")
    (tmp_path / "README.md").write_text(translation.format(sha=sha), encoding="utf-8")


@pytest.fixture
def single(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    module = _module()
    monkeypatch.setattr(module, "TRANSLATIONS", {"README.pt-BR.md": {"en": "README.md"}})
    return module


GOOD = (
    "<!-- i18n-source: README.pt-BR.md sha256:{sha} -->\n# Title\n\n"
    "```bash\necho oi\n```\n\n[usage](outro.md)\n"
)


def test_up_to_date_translation_passes(tmp_path: Path, single: ModuleType) -> None:
    _fixture(tmp_path, single, GOOD)
    result = single.check(tmp_path)
    assert result.errors == []
    assert result.stale == []


def test_changed_source_marks_translation_stale(tmp_path: Path, single: ModuleType) -> None:
    _fixture(tmp_path, single, GOOD)
    with (tmp_path / "README.pt-BR.md").open("a", encoding="utf-8") as fh:
        fh.write("\nNova seção.\n")
    result = single.check(tmp_path)
    assert result.errors == []
    assert result.stale == ["README.md"]


@pytest.mark.parametrize(
    ("translation", "message"),
    [
        ("# Title\n```bash\necho oi\n```\n", "sem o marcador"),
        (GOOD.replace("```bash\necho oi\n```\n", ""), "blocos de código"),
        (GOOD.replace("outro.md", "inexistente.md"), "link quebrado"),
        (GOOD.replace("README.pt-BR.md sha", "docs/x.md sha"), "marcador aponta"),
    ],
)
def test_structural_problems_are_errors(
    tmp_path: Path, single: ModuleType, translation: str, message: str
) -> None:
    _fixture(tmp_path, single, translation)
    errors = single.check(tmp_path).errors
    assert len(errors) == 1
    assert message in errors[0]


def test_missing_translation_is_an_error(tmp_path: Path, single: ModuleType) -> None:
    (tmp_path / "README.pt-BR.md").write_text("# T\n", encoding="utf-8")
    assert "ausente" in single.check(tmp_path).errors[0]
