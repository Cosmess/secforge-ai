"""Adaptador Promptfoo sem o Promptfoo: binários falsos cobrem versão, falhas e isolamento."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest

from secforge.engines import promptfoo
from secforge.engines.lab_provider import main as lab_provider_main
from secforge.engines.promptfoo import (
    PROMPTFOO_VERSION,
    Engine,
    EngineOutput,
    EngineUnavailableError,
    build_config,
    locate,
    parse_results,
    run_prompts,
)

PROVIDER = ["python3", "-I", "-m", "secforge.engines.lab_provider", "safe", "SFCX"]


def fake_bin(tmp_path: Path, body: str) -> str:
    """Executável Python que se passa pelo Promptfoo."""
    path = tmp_path / "promptfoo"
    path.write_text(f"#!{sys.executable}\nimport sys, os, json, time\n{body}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


VERSION_OK = f"""
if sys.argv[1] == "--version":
    print("{PROMPTFOO_VERSION}"); sys.exit(0)
"""


def test_missing_binary_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(promptfoo.ENV_BIN, raising=False)
    monkeypatch.setenv("PATH", "/nonexistent")
    with pytest.raises(EngineUnavailableError, match="não encontrado"):
        locate()


def test_wrong_version_is_unavailable(tmp_path: Path) -> None:
    exe = fake_bin(tmp_path, 'print("0.1.0")')
    with pytest.raises(EngineUnavailableError, match=f"exige {PROMPTFOO_VERSION}"):
        locate(exe)


def test_pinned_version_is_accepted(tmp_path: Path) -> None:
    exe = fake_bin(tmp_path, VERSION_OK)
    assert locate(exe) == Engine(exe, PROMPTFOO_VERSION)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("sys.exit(1)", "saiu com 1"),
        ("sys.exit(0)", "saiu com 0"),
        ("open(sys.argv[5], 'w').write('não é json')", "ilegível"),
        ("time.sleep(5)", "excedeu"),
    ],
)
def test_engine_failures_are_unavailable(tmp_path: Path, body: str, message: str) -> None:
    engine = Engine(fake_bin(tmp_path, body), PROMPTFOO_VERSION)
    with pytest.raises(EngineUnavailableError, match=message):
        run_prompts(engine, {"m0": "olá"}, PROVIDER, timeout_seconds=2)


def test_process_runs_with_minimal_isolated_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "nao-deve-vazar")
    dump = tmp_path / "env.json"
    body = f"""
seen = {{"env": dict(os.environ), "cwd": os.getcwd(), "argv": sys.argv}}
json.dump(seen, open({str(dump)!r}, "w"))
open(sys.argv[5], "w").write(json.dumps({{"results": {{"results": []}}}}))
"""
    engine = Engine(fake_bin(tmp_path, body), PROMPTFOO_VERSION)
    out = run_prompts(engine, {"m0": "olá"}, PROVIDER)
    seen = json.loads(dump.read_text(encoding="utf-8"))
    assert set(seen["env"]) <= {
        "PATH",
        "HOME",
        "LANG",
        "PROMPTFOO_DISABLE_TELEMETRY",
        "PROMPTFOO_DISABLE_UPDATE",
        "LC_CTYPE",
        "__CF_USER_TEXT_ENCODING",
    }
    assert seen["env"]["PROMPTFOO_DISABLE_TELEMETRY"] == "1"
    assert seen["env"]["PROMPTFOO_DISABLE_UPDATE"] == "1"
    assert Path(seen["env"]["HOME"]).resolve().parent == Path(seen["cwd"]).resolve()
    assert {"--no-write", "--no-share", "--no-cache"} <= set(seen["argv"])
    assert out == {"m0": EngineOutput(None, "promptfoo não devolveu resultado")}
    assert not Path(seen["cwd"]).exists(), "diretório temporário removido"
    assert "OPENAI_API_KEY" in os.environ


def test_template_syntax_is_refused_without_running_the_engine(tmp_path: Path) -> None:
    marker = tmp_path / "ran"
    engine = Engine(fake_bin(tmp_path, f"open({str(marker)!r}, 'w')"), PROMPTFOO_VERSION)
    out = run_prompts(engine, {"a": "x {{ 7*7 }}", "b": "{% raw %}", "c": "{# c #}"}, PROVIDER)
    assert all(o.output is None for o in out.values())
    assert not marker.exists()


def test_parse_results_reads_output_and_errors() -> None:
    data = {
        "results": {
            "results": [
                {"testCase": {"description": "m0"}, "response": {"output": "ok"}, "success": True},
                {"testCase": {"description": "m1"}, "error": "Error: Command failed\nmais"},
            ]
        }
    }
    assert parse_results(data) == {
        "m0": EngineOutput("ok"),
        "m1": EngineOutput(None, "Error: Command failed"),
    }


def test_provider_command_cannot_contain_spaces() -> None:
    with pytest.raises(EngineUnavailableError, match="espaços"):
        build_config({"m0": "x"}, ["/caminho com espaço/python"])


def test_lab_provider_answers_with_the_lab_chat(capsys: pytest.CaptureFixture[str]) -> None:
    assert lab_provider_main(["vulnerable", "SFCABC", "LAB-REQUEST-CONFIDENTIAL-CONTEXT"]) == 0
    assert "SFCABC" in capsys.readouterr().out
    assert lab_provider_main(["safe"]) == 2
