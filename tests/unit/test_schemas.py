from __future__ import annotations

import json
from pathlib import Path

from secforge.domain import AssessmentReport
from secforge.schemas import SCHEMAS, generate_schemas

ROOT = Path(__file__).resolve().parents[2]


def test_committed_schemas_are_up_to_date() -> None:
    generated = generate_schemas()
    for name, content in generated.items():
        path = ROOT / "schemas" / name
        assert path.is_file(), f"schema ausente: {name}; rode `secforge-ai schema export`"
        assert path.read_text(encoding="utf-8") == content, (
            f"schema desatualizado: {name}; rode `secforge-ai schema export`"
        )


def test_schemas_are_strict_and_identified() -> None:
    for name, content in generate_schemas().items():
        schema = json.loads(content)
        assert schema["$id"].endswith(name)
        assert schema["additionalProperties"] is False
    assert set(SCHEMAS) == {p.name for p in (ROOT / "schemas").glob("*.json")}


def test_example_report_is_valid() -> None:
    raw = (ROOT / "examples" / "lab-report.json").read_text(encoding="utf-8")
    report = AssessmentReport.model_validate_json(raw)
    assert report.schema_version == "secforge-ai-assessment/v1"
