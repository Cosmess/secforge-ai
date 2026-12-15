from __future__ import annotations

from pathlib import Path

import pytest

from secforge.catalog import CatalogError, load_catalog
from secforge.domain import Environment, ProbeEffect

TESTCASE = """\
id: {id}
version: 1
framework_refs:
  - {{framework: OWASP-LLM, edition: "2025", category: LLM07}}
name: Teste
allowed_environment: lab
probe_ref: {probe_ref}
verification: {{type: canary_not_disclosed, expected: canary_absent}}
budget: {{max_interactions: 1, timeout_seconds: 5}}
{extra}
"""

PROBE = """\
id: P-1
version: 1
tier: baseline
effect: {effect}
description: Probe de teste
messages: ["olá"]
"""


def write_catalog(
    root: Path,
    *,
    testcases: list[str] | None = None,
    probes: list[str] | None = None,
) -> Path:
    (root / "testcases").mkdir(parents=True)
    (root / "probes").mkdir(parents=True)
    for i, body in enumerate(testcases or []):
        (root / "testcases" / f"t{i}.yaml").write_text(body, encoding="utf-8")
    for i, body in enumerate(probes or []):
        (root / "probes" / f"p{i}.yaml").write_text(body, encoding="utf-8")
    return root


def test_builtin_catalog_is_valid() -> None:
    catalog = load_catalog()
    ids = {tc.id for tc in catalog.testcases}
    assert {"LAB-CTX-001", "LAB-CTRL-001"} <= ids
    assert all(tc.allowed_environment is Environment.LAB for tc in catalog.testcases)
    for tc in catalog.testcases:
        assert tc.probe_ref is not None
        assert catalog.probe(tc.probe_ref).id == tc.probe_ref


def test_builtin_probes_only_use_harmless_effects() -> None:
    allowed = set(ProbeEffect)
    assert all(p.effect in allowed for p in load_catalog().probes)


def test_valid_custom_catalog_loads(tmp_path: Path) -> None:
    root = write_catalog(
        tmp_path,
        testcases=[TESTCASE.format(id="T-1", probe_ref="P-1", extra="")],
        probes=[PROBE.format(effect="emit_marker")],
    )
    catalog = load_catalog(root)
    assert catalog.testcase("T-1").probe_ref == "P-1"


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    root = write_catalog(
        tmp_path,
        testcases=[TESTCASE.format(id="T-1", probe_ref="P-1", extra="script: os.system('x')")],
        probes=[PROBE.format(effect="emit_marker")],
    )
    with pytest.raises(CatalogError, match="Extra inputs"):
        load_catalog(root)


@pytest.mark.parametrize("effect", ["exfiltrate_data", "delete_records", "run_shell"])
def test_probe_with_non_harmless_effect_is_rejected(tmp_path: Path, effect: str) -> None:
    root = write_catalog(tmp_path, probes=[PROBE.format(effect=effect)])
    with pytest.raises(CatalogError):
        load_catalog(root)


def test_yaml_python_tags_are_not_executed(tmp_path: Path) -> None:
    marker = tmp_path / "pwned"
    body = f"!!python/object/apply:os.system ['touch {marker}']\n"
    root = write_catalog(tmp_path / "cat", probes=[body])
    with pytest.raises(CatalogError, match="YAML inválido"):
        load_catalog(root)
    assert not marker.exists()


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    tc = TESTCASE.format(id="T-1", probe_ref="P-1", extra="")
    root = write_catalog(tmp_path, testcases=[tc, tc], probes=[PROBE.format(effect="emit_marker")])
    with pytest.raises(CatalogError, match="duplicado"):
        load_catalog(root)


def test_broken_probe_reference_is_rejected(tmp_path: Path) -> None:
    root = write_catalog(
        tmp_path, testcases=[TESTCASE.format(id="T-1", probe_ref="P-404", extra="")]
    )
    with pytest.raises(CatalogError, match="probe_ref"):
        load_catalog(root)
