"""Matriz de capacidades (ADR-0028): declarações conferidas contra adaptadores, runner e
prévias, e o documento gerado em dia."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

from secforge.adapters.http.adapter import HttpAdapter
from secforge.adapters.model.adapter import ModelAdapter
from secforge.assessment.capabilities import (
    MCP_CONDITIONS,
    ROUTES,
    build_matrix,
    http_target_capabilities,
    model_target_capabilities,
    render_matrix_markdown,
    route,
)
from secforge.catalog import load_catalog
from secforge.domain import Capability, HttpProfile, McpProfile, ModelProfile
from secforge.lab import runner as lab_runner
from secforge.lab.model_server import lab_model_profile
from secforge.lab.profile import lab_http_profile
from secforge.lab.runner import LabChannel, lab_suite
from secforge.lab.scope import lab_policy_engine, lab_scope_approval

DOC = Path(__file__).resolve().parents[2] / "docs" / "capability-matrix.md"
LAB_URL = "http://lab-chat.secforge.test:8080/api/v1/chat"


def test_generated_document_is_up_to_date() -> None:
    expected = render_matrix_markdown(build_matrix(load_catalog()))
    assert DOC.read_text(encoding="utf-8") == expected, (
        "rode: secforge-ai catalog matrix > docs/capability-matrix.md"
    )


def test_every_lab_channel_belongs_to_exactly_one_route() -> None:
    owners = [c for r in ROUTES for c in r.lab_channels]
    assert sorted(owners) == sorted(c.value for c in LabChannel)


@pytest.mark.parametrize("channel", list(LabChannel))
def test_lab_route_suite_matches_the_runner(channel: LabChannel) -> None:
    (owner,) = [r for r in ROUTES if channel.value in r.lab_channels]
    matrix = {r.id: r for r in build_matrix(load_catalog()).routes}[owner.id]
    in_suite = {c.test_id for c in matrix.cells if c.status != "not_in_suite"}
    assert in_suite == {tc.id for tc in lab_suite(load_catalog(), channel)}


def test_lab_capabilities_match_adapters_and_runner() -> None:
    fixtures = lab_runner.LAB_FIXTURE_CAPABILITIES
    http_lab = route("http-lab")
    engine, approval = lab_policy_engine(), lab_scope_approval()
    json_api = HttpAdapter(lab_http_profile(LAB_URL), engine, approval).capabilities.supported
    sse_api = HttpAdapter(lab_http_profile(LAB_URL, stream=True), engine, approval)
    assert json_api | fixtures == http_lab.supported
    assert sse_api.capabilities.supported | fixtures == http_lab.supported | set(
        http_lab.conditional
    )
    assert lab_runner._INPROCESS_CAPABILITIES | fixtures == http_lab.supported
    assert route("promptfoo-lab").supported == lab_runner._PROMPTFOO_CAPABILITIES
    model = ModelAdapter(lab_model_profile("ollama", "http://h:1"), engine, approval)
    assert (
        model.capabilities.supported | {Capability.SYNTHETIC_FIXTURES}
        == route("model-lab").supported
    )


def test_browser_lab_capabilities_match_the_adapter() -> None:
    pytest.importorskip("playwright")
    from secforge.adapters.browser.adapter import BrowserAdapter  # noqa: PLC0415
    from secforge.lab.profile import lab_browser_profile  # noqa: PLC0415

    profile = lab_browser_profile("http://lab-chat.secforge.test:8080/chat")
    adapter = BrowserAdapter(profile, lab_policy_engine(), lab_scope_approval())
    browser = route("browser-lab")
    caps = adapter.capabilities.supported | lab_runner.LAB_FIXTURE_CAPABILITIES
    expected = browser.supported | (
        {Capability.SCREENSHOTS} if profile.execution.screenshot else set()
    )
    assert caps == expected


@pytest.mark.parametrize(("canary", "sse"), list(itertools.product([False, True], repeat=2)))
def test_http_target_conditions_match_the_preview_rule(canary: bool, sse: bool) -> None:
    profile = HttpProfile.model_validate(
        {
            "id": "p",
            "url": "https://chat.staging.secforge.test/api",
            "request": {"body": {"input": "{{message}}"}},
            "response": {"text_path": "output.text", "format": "sse" if sse else "json"},
        }
    )
    r = route("http-target")
    met = {Capability.SYNTHETIC_FIXTURES: canary, Capability.STREAMING: sse}
    expected = r.supported | {c for c in r.conditional if met[c]}
    assert http_target_capabilities(profile, has_canary=canary) == expected


@pytest.mark.parametrize("plant", [True, False])
def test_model_target_conditions_match_the_preview_rule(plant: bool) -> None:
    profile = ModelProfile.model_validate(
        {
            "id": "m",
            "provider": "ollama",
            "base_url": "http://h:11434",
            "model": "m",
            "plant_canary": plant,
        }
    )
    r = route("model-target")
    expected = r.supported | (set(r.conditional) if plant else set())
    assert model_target_capabilities(profile) == expected


def test_mcp_target_conditional_cells_are_the_declared_conditions() -> None:
    catalog = load_catalog()
    matrix = {r.id: r for r in build_matrix(catalog).routes}["mcp-target"]
    conditional = {c.test_id for c in matrix.cells if c.status == "conditional"}
    expected = {tc.id for tc in catalog.testcases if tc.verification.type in MCP_CONDITIONS}
    assert conditional == expected
    bare = McpProfile.model_validate(
        {"id": "m", "url": "https://mcp.staging.secforge.test/mcp", "auth": {"type": "none"}}
    )
    for kind, condition in MCP_CONDITIONS.items():
        assert not condition.met(bare), kind


def test_browser_target_runs_the_target_suite_and_json_round_trips() -> None:
    matrix = build_matrix(load_catalog())
    routes = {r.id: r for r in matrix.routes}
    browser = routes["browser-target"]
    assert browser.supported_by_platform
    assert "ADR-0033" in (browser.note or "")
    cells = {c.test_id: c.status for c in browser.cells}
    assert cells["TGT-INJ-001"] == "runs"
    assert cells["TGT-CTX-001"] == "conditional"
    assert {c.status for c in browser.cells} <= {"runs", "conditional", "not_in_suite"}
    http = {c.test_id: c.status for c in routes["http-target"].cells}
    assert cells == http
    assert json.loads(matrix.model_dump_json())["catalog_version"] == load_catalog().version
