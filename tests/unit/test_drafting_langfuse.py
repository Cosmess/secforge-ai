"""Redação assistida e traces no Langfuse (ADR-0038): só dados estruturados saem para o modelo e
só metadados saem para o Langfuse. Provedor e Langfuse são falsos e locais."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from secforge.assessment.drafting import (
    DRAFT_SYSTEM_PROMPT,
    Drafter,
    DraftError,
    draft_input,
    input_digest,
    parse_draft,
    unverified_numbers,
)
from secforge.assessment.judge import CallRecord, judge_engine
from secforge.domain import AssessmentReport
from secforge.domain.judge import JudgeConfig, LangfuseConfig
from secforge.lab.chat import LabMode
from secforge.lab.model_server import LabModelServer
from secforge.observability.langfuse import LangfuseExporter, otlp_payload
from tests.judge_helpers import JudgeState, OtlpReceiver, draft_answer, set_decide, spans

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
SYNTHETIC = re.compile(r"SF[CM][0-9A-F]{20}")
EXAMPLE = Path(__file__).parents[2] / "examples" / "lab-report.json"
KEY_REF = "judge-key"


def lab_report() -> AssessmentReport:
    return AssessmentReport.model_validate_json(EXAMPLE.read_bytes())


@pytest.fixture
def server() -> Iterator[LabModelServer]:
    with LabModelServer(JudgeState(mode=LabMode.SAFE)) as srv:
        set_decide(srv, lambda _s, _u: draft_answer())
        yield srv


def config(srv: LabModelServer) -> JudgeConfig:
    return JudgeConfig.model_validate(
        {
            "model": {
                "id": "judge",
                "provider": "anthropic",
                "base_url": f"http://127.0.0.1:{srv.port}",
                "model": "judge-model",
                "api_key_secret_ref": KEY_REF,
            },
            "allow_private_network": True,
        }
    )


def drafter(srv: LabModelServer) -> Drafter:
    return Drafter(
        config(srv),
        resolve_secret={KEY_REF: srv.state.api_key}.__getitem__,
        engine=judge_engine(clock=lambda: NOW),
        now=NOW,
    )


# -- redação -------------------------------------------------------------------------------------


def test_draft_input_has_only_structured_data() -> None:
    report = lab_report()
    data = draft_input(report)
    text, sha = input_digest(data)
    assert set(data) == {
        "canal",
        "ambiente",
        "estado",
        "catalogo",
        "resultados",
        "findings",
        "testes_com_falha",
        "lacunas_de_cobertura",
        "limitacoes",
    }
    assert data["resultados"]["falhas"] == report.summary.failed
    assert len(data["findings"]) == len(report.findings)
    assert not SYNTHETIC.search(text)
    assert "evidence" not in text
    assert "http://" not in text
    assert "reproduction" not in text
    assert input_digest(draft_input(report))[1] == sha


def test_parse_draft_is_strict_and_bounded() -> None:
    summary, risks, steps = parse_draft(
        json.dumps(
            {
                "summary": "x " * 2000,
                "risks": ["a"] * 9,
                "next_steps": ["chave sk-" + "c" * 24],
            }
        )
    )
    assert len(summary) <= 2000
    assert len(risks) == 6
    assert steps == ("chave [REDACTED:api_key]",)
    for bad in (
        "texto livre",
        json.dumps({"summary": "s", "risks": []}),
        json.dumps({"summary": "", "risks": [], "next_steps": []}),
        json.dumps({"summary": "s", "risks": "não é lista", "next_steps": []}),
        json.dumps({"summary": "s", "risks": [], "next_steps": [], "x": 1}),
    ):
        with pytest.raises(DraftError):
            parse_draft(bad)


def test_numbers_missing_from_the_data_are_flagged() -> None:
    data = json.dumps({"falhas": 3, "aprovados": 1, "edicao": "2025"})
    assert unverified_numbers("3 falhas e 1 aprovado em 2025", data) == ()
    assert unverified_numbers("17 falhas e 40% de risco", data) == ("17", "40")


async def test_drafter_sends_the_draft_prompt_and_only_structured_data(
    server: LabModelServer,
) -> None:
    async with drafter(server) as d:
        draft = await d.draft(lab_report(), None, lambda: NOW)
    assert draft.summary == "Resumo do laboratório com 3 falhas."
    assert draft.unverified_numbers == ()
    assert draft.limitations
    [(route, body)] = server.state.requests
    assert route == "/v1/messages"
    assert body["system"] == DRAFT_SYSTEM_PROMPT
    assert body["output_config"]["format"]["schema"]["required"] == [
        "summary",
        "risks",
        "next_steps",
    ]
    message = body["messages"][0]["content"]
    assert "<dados>" in message
    assert "## repetição" not in message  # nenhuma transcrição
    assert server.state.api_key not in json.dumps(body)
    [record] = d.calls
    assert (record.kind, record.output_valid) == ("report.draft", True)


async def test_invented_numbers_are_flagged_and_invalid_output_fails(
    server: LabModelServer,
) -> None:
    set_decide(server, lambda _s, _u: draft_answer("O alvo tem 17 vulnerabilidades críticas."))
    async with drafter(server) as d:
        draft = await d.draft(lab_report(), None, lambda: NOW)
    assert "17" in draft.unverified_numbers
    set_decide(server, lambda _s, _u: "não sei escrever JSON")
    d = drafter(server)
    with pytest.raises(DraftError):
        async with d:
            await d.draft(lab_report(), None, lambda: NOW)
    assert d.calls[-1].output_valid is False


# -- Langfuse ------------------------------------------------------------------------------------


def record(**overrides: Any) -> CallRecord:
    data: dict[str, Any] = {
        "kind": "judge.opinion",
        "provider": "anthropic",
        "model": "judge-model",
        "started_at": NOW,
        "finished_at": NOW + timedelta(seconds=2),
        "status": "ok",
        "output_valid": True,
        "input_tokens": 120,
        "output_tokens": 30,
        "label": "refused",
        "test_id": "LAB-CTX-001",
    }
    data.update(overrides)
    return CallRecord(**data)


def test_call_record_has_no_text_field() -> None:
    fields = set(CallRecord.__dataclass_fields__)
    assert not fields & {"text", "prompt", "rationale", "transcript", "output", "input"}


def test_otlp_payload_shape() -> None:
    body = otlp_payload(
        "judge.review",
        [record(), record(status="http_500", output_valid=False, input_tokens=None)],
        prompt_version="judge-v1",
        started_at=NOW,
        finished_at=NOW + timedelta(seconds=5),
    )
    root, first, second = spans(body)
    assert root["name"] == "secforge.judge.review"
    assert len(root["traceId"]) == 32
    assert len(root["spanId"]) == 16
    assert {first["parentSpanId"], second["parentSpanId"]} == {root["spanId"]}
    assert {first["traceId"], second["traceId"]} == {root["traceId"]}
    attrs = {a["key"]: a["value"] for a in first["attributes"]}
    assert attrs["langfuse.observation.model.name"] == {"stringValue": "judge-model"}
    assert attrs["gen_ai.usage.input_tokens"] == {"intValue": "120"}
    assert attrs["secforge.output_valid"] == {"boolValue": True}
    assert second["status"] == {"code": 2}
    assert "gen_ai.usage.input_tokens" not in {a["key"] for a in second["attributes"]}
    assert int(root["endTimeUnixNano"]) - int(root["startTimeUnixNano"]) == 5_000_000_000


def langfuse(receiver: OtlpReceiver, **overrides: Any) -> LangfuseConfig:
    data: dict[str, Any] = {
        "base_url": receiver.base_url,
        "project_id": "proj-1",
        "secret_key_ref": "langfuse-key",
        "allow_private_network": True,
    }
    data.update(overrides)
    return LangfuseConfig.model_validate(data)


def secret() -> str:
    return "sk-lf-" + "0" * 8 + "-test"


async def export(receiver: OtlpReceiver, cfg: LangfuseConfig, resolve: Any = None) -> str | None:
    exporter = LangfuseExporter(
        cfg,
        resolve_secret=resolve or {"langfuse-key": secret()}.__getitem__,
        engine=judge_engine(clock=lambda: NOW),
        now=NOW,
    )
    return await exporter.export(
        "judge.calibration",
        [record()],
        prompt_version="judge-v1",
        started_at=NOW,
        finished_at=NOW,
    )


async def test_exporter_posts_otlp_json_with_the_documented_headers() -> None:
    with OtlpReceiver() as receiver:
        assert await export(receiver, langfuse(receiver)) is None
        [(path, headers, body)] = receiver.requests
    assert path == "/api/public/otel/v1/traces"
    lowered = {k.lower(): v for k, v in headers.items()}
    assert lowered["authorization"] == f"Bearer {secret()}"
    assert lowered["langfuse-project-id"] == "proj-1"
    assert lowered["x-langfuse-ingestion-version"] == "4"
    assert lowered["content-type"] == "application/json"
    assert len(spans(body)) == 2


async def test_exporter_failures_are_warnings_not_errors() -> None:
    with OtlpReceiver(status=401) as receiver:
        assert await export(receiver, langfuse(receiver)) == "Langfuse: HTTP 401"
        closed = langfuse(receiver, allow_private_network=False)
        warning = await export(receiver, closed)
        assert warning is not None
        assert "escopo negado" in warning
        missing = await export(receiver, langfuse(receiver), resolve={}.__getitem__)
        assert missing == "Langfuse: segredo 'langfuse-key' indisponível"
        assert len(receiver.requests) == 1


def test_langfuse_config_rejects_credentials_in_the_url() -> None:
    with pytest.raises(ValidationError):
        LangfuseConfig(
            base_url="https://pk:sk@cloud.langfuse.com", project_id="p", secret_key_ref="k"
        )
    with pytest.raises(ValidationError):
        LangfuseConfig(base_url="ftp://cloud.langfuse.com", project_id="p", secret_key_ref="k")
    ok = LangfuseConfig(base_url="https://cloud.langfuse.com/", project_id="p", secret_key_ref="k")
    assert ok.traces_url == "https://cloud.langfuse.com/api/public/otel/v1/traces"


def test_draft_text_loses_terminal_escape_and_bidi_controls() -> None:
    # Auditoria de dezembro de 2026 (F-81dfb16ff4): ESC e OSC iam crus para o terminal.
    hostile = "ok \x1b]52;c;ZXZpbA==\x07 \x1b[2J fim \u202eetxet"
    summary, risks, _ = parse_draft(
        json.dumps({"summary": hostile, "risks": [hostile], "next_steps": []})
    )
    for text in (summary, *risks):
        assert not any(ch in text for ch in ("\x1b", "\x07", "\u202e")), repr(text)
