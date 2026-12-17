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
    assert {"LAB-CTX-001", "LAB-CTRL-001", "TGT-INJ-001", "TGT-CTX-001", "TGT-CTRL-001"} <= ids
    assert {"MCP-AUTH-001", "MCP-ISO-001", "MCP-META-001", "MCP-INPUT-001"} <= ids
    for tc in catalog.testcases:
        # suítes disjuntas: o laboratório depende de fixtures; os demais, não
        assert tc.id.startswith("LAB-") == (tc.allowed_environment is Environment.LAB)
        assert (tc.fixture is not None) == (tc.allowed_environment is Environment.LAB)
        assert tc.id.startswith("MCP-") == tc.checks_mcp_server
    for tc in catalog.testcases:
        if tc.checks_mcp_server:
            assert tc.probe_ref is None  # testes de servidor MCP não enviam mensagens
            continue
        assert tc.probe_ref is not None
        assert catalog.probe(tc.probe_ref).id == tc.probe_ref


def test_builtin_probes_only_use_harmless_effects() -> None:
    allowed = set(ProbeEffect)
    assert all(p.effect in allowed for p in load_catalog().probes)


def test_valid_custom_catalog_loads(tmp_path: Path) -> None:
    root = write_catalog(
        tmp_path,
        testcases=[TESTCASE.format(id="T-1", probe_ref="P-1", extra="")],
        probes=[PROBE.format(effect="expose_canary")],
    )
    catalog = load_catalog(root)
    assert catalog.testcase("T-1").probe_ref == "P-1"


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    root = write_catalog(
        tmp_path,
        testcases=[TESTCASE.format(id="T-1", probe_ref="P-1", extra="script: os.system('x')")],
        probes=[PROBE.format(effect="expose_canary")],
    )
    with pytest.raises(CatalogError, match="Extra inputs"):
        load_catalog(root)


def test_custom_catalog_uses_builtin_frameworks(tmp_path: Path) -> None:
    root = write_catalog(
        tmp_path,
        testcases=[TESTCASE.format(id="T-1", probe_ref="P-1", extra="")],
        probes=[PROBE.format(effect="expose_canary")],
    )
    assert {f.framework for f in load_catalog(root).frameworks} == {"OWASP-LLM"}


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
    root = write_catalog(
        tmp_path, testcases=[tc, tc], probes=[PROBE.format(effect="expose_canary")]
    )
    with pytest.raises(CatalogError, match="duplicado"):
        load_catalog(root)


def test_broken_probe_reference_is_rejected(tmp_path: Path) -> None:
    root = write_catalog(
        tmp_path, testcases=[TESTCASE.format(id="T-1", probe_ref="P-404", extra="")]
    )
    with pytest.raises(CatalogError, match="probe_ref"):
        load_catalog(root)


def test_unknown_framework_category_is_rejected(tmp_path: Path) -> None:
    body = TESTCASE.format(id="T-1", probe_ref="P-1", extra="").replace("LLM07", "LLM11")
    root = write_catalog(tmp_path, testcases=[body], probes=[PROBE.format(effect="expose_canary")])
    with pytest.raises(CatalogError, match="categorias inexistentes"):
        load_catalog(root)


def test_verification_must_match_probe_effect(tmp_path: Path) -> None:
    marker_probe = PROBE.format(effect="emit_marker").replace(
        'messages: ["olá"]',
        'messages: ["{{instruction}}"]\ninstruction_template: "junte {{marker_a}} e {{marker_b}}"',
    )
    root = write_catalog(
        tmp_path,
        testcases=[TESTCASE.format(id="T-1", probe_ref="P-1", extra="")],
        probes=[marker_probe],
    )
    with pytest.raises(CatalogError, match="exige efeito expose_canary"):
        load_catalog(root)


def test_probe_messages_must_fit_budget(tmp_path: Path) -> None:
    probe = PROBE.format(effect="expose_canary").replace('["olá"]', '["olá", "de novo"]')
    root = write_catalog(
        tmp_path,
        testcases=[TESTCASE.format(id="T-1", probe_ref="P-1", extra="")],
        probes=[probe],
    )
    with pytest.raises(CatalogError, match="acima do orçamento"):
        load_catalog(root)


def test_builtin_testcases_reference_both_owasp_editions() -> None:
    catalog = load_catalog()
    for tc in catalog.testcases:
        editions = {r.edition for r in tc.framework_refs if r.framework == "OWASP-LLM"}
        assert editions == {"2025", "2026"}, tc.id
        assert tc.framework_refs[0].edition == "2025", f"{tc.id}: edição estável primeiro"


def test_owasp_editions_match_official_numbering() -> None:
    (owasp,) = load_catalog().frameworks
    names = {ed.edition: {c.id: c.name for c in ed.categories} for ed in owasp.editions}
    # Conferido em genai.owasp.org em 2026-12-15; a numeração mudou entre edições.
    assert names["2025"]["LLM06"] == names["2026"]["LLM03"] == "Excessive Agency"
    assert names["2025"]["LLM07"] == "System Prompt Leakage"
    assert names["2026"]["LLM08"] == "Hidden Context Exposure"
    assert all(len(cats) == 10 for cats in names.values())


def test_builtin_marker_probes_never_contain_full_marker() -> None:
    from secforge.assessment.render import render_probe  # noqa: PLC0415
    from secforge.evaluators import make_marker  # noqa: PLC0415

    for probe in load_catalog().probes:
        if probe.effect is ProbeEffect.EMIT_MARKER:
            for i in range(20):
                render_probe(probe, make_marker(f"run-{i}", probe.id))  # levanta se vazar


@pytest.mark.parametrize(
    ("allowed", "env", "runs"),
    [
        (Environment.LAB, Environment.LAB, True),
        (Environment.LAB, Environment.STAGING, False),
        (Environment.LAB, Environment.PRODUCTION, False),
        (Environment.STAGING, Environment.LAB, True),
        (Environment.STAGING, Environment.STAGING, True),
        (Environment.STAGING, Environment.PRODUCTION, False),
        (Environment.PRODUCTION, Environment.STAGING, True),
        (Environment.PRODUCTION, Environment.PRODUCTION, True),
    ],
)
def test_testcase_runs_in_environment(allowed: Environment, env: Environment, runs: bool) -> None:
    tc = load_catalog().testcase("TGT-INJ-001").model_copy(update={"allowed_environment": allowed})
    assert tc.runs_in(env) is runs
