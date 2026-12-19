"""JSON Schemas versionados, gerados a partir dos contratos de domínio.

Os arquivos em `schemas/` são gerados por `secforge-ai schema export` e conferidos por teste:
qualquer mudança de contrato precisa vir acompanhada dos schemas atualizados.
"""

from __future__ import annotations

import json

from pydantic import BaseModel

from secforge.domain import (
    AssessmentReport,
    BrowserProfile,
    Framework,
    HttpProfile,
    McpProfile,
    ModelProfile,
    Probe,
    ScopeApproval,
    TargetDefinition,
    TestCase,
    WebSocketProfile,
)
from secforge.domain.judge import CalibrationReport, JudgeConfig, JudgeReview, ReportDraft

SCHEMA_BASE_URI = "https://github.com/Cosmess/secforge-ai/schemas"

SCHEMAS: dict[str, type[BaseModel]] = {
    "assessment-report.v1.json": AssessmentReport,
    "browser-profile.v1.json": BrowserProfile,
    "framework.v1.json": Framework,
    "http-profile.v1.json": HttpProfile,
    "judge-calibration.v1.json": CalibrationReport,
    "judge-config.v1.json": JudgeConfig,
    "judge-review.v1.json": JudgeReview,
    "mcp-profile.v1.json": McpProfile,
    "model-profile.v1.json": ModelProfile,
    "probe.v1.json": Probe,
    "report-draft.v1.json": ReportDraft,
    "scope-approval.v1.json": ScopeApproval,
    "target.v1.json": TargetDefinition,
    "testcase.v1.json": TestCase,
    "websocket-profile.v1.json": WebSocketProfile,
}


def generate_schemas() -> dict[str, str]:
    """Devolve {nome do arquivo: conteúdo JSON} de forma determinística."""
    out: dict[str, str] = {}
    for name, model in SCHEMAS.items():
        schema = model.model_json_schema(mode="validation")
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{SCHEMA_BASE_URI}/{name}",
            **schema,
        }
        out[name] = json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return out
