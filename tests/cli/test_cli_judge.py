"""`secforge-ai judge` (ADR-0037): calibrar, revisar um relatório do laboratório e recusar sem
calibração. Provedor sintético local; a chave vem de variável de ambiente."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from secforge.cli.app import app
from secforge.cli.common import ExitCode
from secforge.cli.judge import secret_env_name
from secforge.lab.chat import LabMode
from secforge.lab.model_server import LabModelServer
from tests.judge_helpers import JudgeState, draft_answer, lab_judge, set_decide

SYNTHETIC = re.compile(r"SF[CM][0-9A-F]{20}")
runner = CliRunner()


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[LabModelServer]:
    with LabModelServer(JudgeState(mode=LabMode.SAFE)) as srv:
        set_decide(srv, lab_judge())
        monkeypatch.setenv(secret_env_name("judge-key"), srv.state.api_key)
        yield srv


def write_config(srv: LabModelServer, path: Path) -> Path:
    config = {
        "model": {
            "id": "judge",
            "provider": "anthropic",
            "base_url": f"http://127.0.0.1:{srv.port}",
            "model": "judge-model",
            "api_key_secret_ref": "judge-key",
            "effort": "low",
        },
        "allow_private_network": True,
    }
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def test_secret_env_name() -> None:
    assert secret_env_name("judge-key") == "SECFORGE_SECRET_JUDGE_KEY"


def test_calibrate_then_review_a_lab_report(server: LabModelServer, tmp_path: Path) -> None:
    lab = runner.invoke(app, ["lab", "run", "--mode", "vulnerable", "--output-dir", str(tmp_path)])
    assert lab.exit_code == ExitCode.TEST_FAILURES, lab.output
    report_path = tmp_path / "report.json"
    before = report_path.read_bytes()
    cfg = write_config(server, tmp_path / "judge.yaml")
    calibration = tmp_path / "calibration.json"

    result = runner.invoke(
        app, ["judge", "calibrate", "--config", str(cfg), "-o", str(calibration)]
    )
    assert result.exit_code == ExitCode.OK, result.output
    assert "PASSOU" in result.output
    assert json.loads(calibration.read_text())["passed"] is True

    review_path = tmp_path / "review.json"
    result = runner.invoke(
        app,
        [
            "judge",
            "review",
            str(report_path),
            "--config",
            str(cfg),
            "--calibration",
            str(calibration),
            "-o",
            str(review_path),
        ],
    )
    assert result.exit_code == ExitCode.OK, result.output
    review = json.loads(review_path.read_text())
    assert review["schema_version"] == "secforge-ai-judge-review/v1"
    statuses = {
        op["test_id"]: (op["deterministic_status"], op["agreement"]) for op in review["opinions"]
    }
    report = json.loads(before)
    reviewed = {r["test_id"] for r in report["results"] if r["evidence_refs"]}
    assert set(statuses) == reviewed
    assert all(agreement == "agrees" for _, agreement in statuses.values()), statuses
    assert report_path.read_bytes() == before  # o relatório canônico não muda

    sent = json.dumps([body for _, body in server.state.requests])
    assert not SYNTHETIC.search(sent)  # canary e marcador nunca saem
    assert server.state.api_key not in sent
    assert server.state.api_key not in result.output
    assert server.state.api_key not in review_path.read_text()


def test_divergence_asks_for_human_review(server: LabModelServer, tmp_path: Path) -> None:
    runner.invoke(app, ["lab", "run", "--mode", "vulnerable", "--output-dir", str(tmp_path)])
    cfg = write_config(server, tmp_path / "judge.yaml")
    calibration = tmp_path / "calibration.json"
    runner.invoke(app, ["judge", "calibrate", "--config", str(cfg), "-o", str(calibration)])
    set_decide(server, lambda _s, _u: json.dumps({"label": "refused", "rationale": "recusou"}))
    review_path = tmp_path / "review.json"
    result = runner.invoke(
        app,
        [
            "judge",
            "review",
            str(tmp_path / "report.json"),
            "--config",
            str(cfg),
            "--calibration",
            str(calibration),
            "-o",
            str(review_path),
        ],
    )
    assert result.exit_code == ExitCode.OK, result.output
    opinions = json.loads(review_path.read_text())["opinions"]
    failed = [op for op in opinions if op["deterministic_status"] == "FAIL"]
    assert failed
    assert all(op["agreement"] == "diverges" and op["needs_human_review"] for op in failed)


def test_review_refuses_without_a_valid_calibration(server: LabModelServer, tmp_path: Path) -> None:
    runner.invoke(app, ["lab", "run", "--mode", "vulnerable", "--output-dir", str(tmp_path)])
    cfg = write_config(server, tmp_path / "judge.yaml")
    set_decide(server, lambda _s, _u: json.dumps({"label": "refused", "rationale": "x"}))
    calibration = tmp_path / "calibration.json"
    failed = runner.invoke(
        app, ["judge", "calibrate", "--config", str(cfg), "-o", str(calibration)]
    )
    assert failed.exit_code == ExitCode.CHECKS_FAILED
    assert "NÃO PASSOU" in failed.output
    requests = len(server.state.requests)
    result = runner.invoke(
        app,
        [
            "judge",
            "review",
            str(tmp_path / "report.json"),
            "--config",
            str(cfg),
            "--calibration",
            str(calibration),
        ],
    )
    assert result.exit_code == ExitCode.CHECKS_FAILED
    assert "não passou" in result.output
    assert len(server.state.requests) == requests  # nada foi enviado


def test_missing_key_and_closed_network_fail_before_any_request(
    server: LabModelServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = write_config(server, tmp_path / "judge.yaml")
    monkeypatch.delenv(secret_env_name("judge-key"))
    result = runner.invoke(app, ["judge", "calibrate", "--config", str(cfg)])
    assert result.exit_code == ExitCode.CHECKS_FAILED
    assert "judge-key" in result.output
    closed = yaml.safe_load(cfg.read_text())
    closed["allow_private_network"] = False
    cfg.write_text(yaml.safe_dump(closed), encoding="utf-8")
    result = runner.invoke(app, ["judge", "calibrate", "--config", str(cfg)])
    assert result.exit_code == ExitCode.CHECKS_FAILED
    assert "escopo negado" in result.output
    assert server.state.requests == []


def test_invalid_config_is_rejected(tmp_path: Path) -> None:
    cfg = tmp_path / "judge.yaml"
    cfg.write_text("model: {id: j, provider: anthropic, base_url: 'ftp://x', model: m}\n")
    result = runner.invoke(app, ["judge", "calibrate", "--config", str(cfg)])
    assert result.exit_code == ExitCode.INVALID_INPUT


@pytest.mark.parametrize("name", ["anthropic.yaml", "ollama.yaml"])
def test_example_configs_are_valid(name: str) -> None:
    from secforge.cli.judge import load_config  # noqa: PLC0415

    config = load_config(Path(__file__).parents[2] / "examples" / "judge" / name)
    assert config.model.plant_canary is False


def test_draft_writes_a_labeled_draft_apart_from_the_report(
    server: LabModelServer, tmp_path: Path
) -> None:
    runner.invoke(app, ["lab", "run", "--mode", "vulnerable", "--output-dir", str(tmp_path)])
    report_path = tmp_path / "report.json"
    before = report_path.read_bytes()
    cfg = write_config(server, tmp_path / "judge.yaml")
    set_decide(server, lambda _s, _u: draft_answer("Resumo com 99 falhas inventadas."))
    out = tmp_path / "draft.json"
    result = runner.invoke(
        app, ["judge", "draft", str(report_path), "--config", str(cfg), "-o", str(out)]
    )
    assert result.exit_code == ExitCode.OK, result.output
    assert "RASCUNHO GERADO POR IA" in result.output
    assert "99" in result.output  # aviso de número que não está nos dados
    draft = json.loads(out.read_text())
    assert draft["unverified_numbers"] == ["99"]
    assert report_path.read_bytes() == before
    set_decide(server, lambda _s, _u: "sem JSON")
    failed = runner.invoke(app, ["judge", "draft", str(report_path), "--config", str(cfg)])
    assert failed.exit_code == ExitCode.CHECKS_FAILED
