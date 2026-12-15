"""Fronteiras de arquitetura (ADR-0003, docs/architecture.md §2)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "secforge"


def imported_modules(package: Path) -> set[str]:
    modules: set[str] = set()
    for file in package.rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                modules.add(node.module)
    return modules


def top_level(modules: set[str]) -> set[str]:
    return {m.split(".")[0] for m in modules}


def test_domain_depends_only_on_stdlib_and_pydantic() -> None:
    imports = imported_modules(SRC / "domain")
    third_party = top_level(imports) - set(sys.stdlib_module_names) - {"secforge", "pydantic"}
    assert third_party == set(), f"dependências proibidas em domain: {third_party}"
    internal = {m for m in imports if m.startswith("secforge.")}
    assert all(m.startswith("secforge.domain") for m in internal), internal


@pytest.mark.parametrize(
    "forbidden",
    ["fastapi", "playwright", "sqlalchemy", "httpx", "requests", "openai", "anthropic", "typer"],
)
def test_core_layers_do_not_import_frameworks(forbidden: str) -> None:
    for layer in ("domain", "scope", "evaluators"):
        assert forbidden not in top_level(imported_modules(SRC / layer)), (layer, forbidden)


def test_no_dynamic_code_execution_in_source() -> None:
    offenders = []
    for file in SRC.rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"eval", "exec", "compile", "__import__"}
            ):
                offenders.append(f"{file.name}:{node.lineno} {node.func.id}")
    assert offenders == []


def test_yaml_is_only_loaded_safely() -> None:
    for file in SRC.rglob("*.py"):
        source = file.read_text(encoding="utf-8")
        for unsafe in ("yaml.load(", "yaml.unsafe_load", "yaml.full_load", "Loader=yaml.Loader"):
            assert unsafe not in source, f"{file.name} usa {unsafe}"


def test_cli_does_not_import_playwright_eagerly() -> None:
    """A instalação básica (sem o extra `browser`) precisa funcionar."""
    import subprocess  # noqa: PLC0415

    code = "import sys, secforge.cli.app; print('playwright' in sys.modules)"
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "False"


def test_cli_does_not_import_server_stack_eagerly() -> None:
    """Sem o extra `server`, a CLI básica continua funcionando (ADR-0020)."""
    import subprocess  # noqa: PLC0415

    code = (
        "import sys, secforge.cli.app; "
        "mods = ('sqlalchemy', 'alembic', 'cryptography', 'fastapi', 'uvicorn'); "
        "print(sorted(m for m in mods if m in sys.modules))"
    )
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "[]"


def test_assessment_layer_is_persistence_free() -> None:
    """Regras de ciclo de vida e triagem ficam puras; só `store` fala com o banco."""
    imports = top_level(imported_modules(SRC / "assessment"))
    assert imports.isdisjoint({"sqlalchemy", "alembic", "fastapi"}), imports
