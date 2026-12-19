from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from secforge import __version__
from secforge.cli.app import app
from secforge.cli.common import ExitCode
from secforge.schemas import SCHEMAS

ROOT = Path(__file__).resolve().parents[2]
runner = CliRunner()


def test_help_lists_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("doctor", "catalog", "lab", "report", "schema"):
        assert command in result.output


def test_no_args_shows_help() -> None:
    result = runner.invoke(app, [])
    assert "Usage" in result.output


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == ExitCode.OK
    assert __version__ in result.output


def test_doctor_passes() -> None:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == ExitCode.OK, result.output
    assert "FALHA" not in result.output


def test_catalog_list_table_and_json() -> None:
    table = runner.invoke(app, ["catalog", "list"])
    assert table.exit_code == ExitCode.OK
    assert "LAB-CTX-001" in table.output
    as_json = runner.invoke(app, ["catalog", "list", "--format", "json"])
    ids = {tc["id"] for tc in json.loads(as_json.output)}
    assert {"LAB-CTX-001", "LAB-CTRL-001"} <= ids


def test_lab_validate_passes() -> None:
    result = runner.invoke(app, ["lab", "validate"])
    assert result.exit_code == ExitCode.OK, result.output
    assert "19/19" in result.output


@pytest.mark.parametrize(
    ("mode", "code"), [("safe", ExitCode.OK), ("vulnerable", ExitCode.TEST_FAILURES)]
)
def test_lab_run_exit_codes_and_outputs(tmp_path: Path, mode: str, code: ExitCode) -> None:
    result = runner.invoke(app, ["lab", "run", "--mode", mode, "--output-dir", str(tmp_path)])
    assert result.exit_code == code, result.output
    assert (tmp_path / "report.json").is_file()
    assert (tmp_path / "report.md").is_file()
    assert len(list((tmp_path / "evidence").glob("*.txt"))) == 4

    rendered = runner.invoke(app, ["report", "render", str(tmp_path / "report.json")])
    assert rendered.exit_code == ExitCode.OK
    assert "# Relatório de avaliação" in rendered.output


def test_report_render_example_to_file(tmp_path: Path) -> None:
    out = tmp_path / "out.md"
    result = runner.invoke(
        app, ["report", "render", str(ROOT / "examples" / "lab-report.json"), "-o", str(out)]
    )
    assert result.exit_code == ExitCode.OK
    assert out.read_text(encoding="utf-8").startswith("# Relatório de avaliação")


def test_report_render_json_format() -> None:
    result = runner.invoke(
        app, ["report", "render", str(ROOT / "examples" / "lab-report.json"), "--format", "json"]
    )
    assert result.exit_code == ExitCode.OK
    assert json.loads(result.output)["schema_version"] == "secforge-ai-assessment/v1"


def test_report_render_missing_file(tmp_path: Path) -> None:
    result = runner.invoke(app, ["report", "render", str(tmp_path / "nope.json")])
    assert result.exit_code == ExitCode.INVALID_INPUT


@pytest.mark.parametrize(
    "content",
    [
        "não é json",
        '{"schema_version": "secforge-ai-assessment/v1"}',
        '{"schema_version": "outro/v9"}',
    ],
)
def test_report_render_invalid_input(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    result = runner.invoke(app, ["report", "render", str(path)])
    assert result.exit_code == ExitCode.INVALID_INPUT


def test_report_render_rejects_path_traversal_in_evidence(tmp_path: Path) -> None:
    data = json.loads((ROOT / "examples" / "lab-report.json").read_text(encoding="utf-8"))
    data["evidence"][0]["uri"] = "../../../tmp/pwned.txt"
    path = tmp_path / "evil.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = runner.invoke(app, ["report", "render", str(path)])
    assert result.exit_code == ExitCode.INVALID_INPUT


def test_schema_export_check_matches_repository() -> None:
    result = runner.invoke(
        app, ["schema", "export", "--check", "--output-dir", str(ROOT / "schemas")]
    )
    assert result.exit_code == ExitCode.OK, result.output


def test_schema_export_check_detects_stale(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "schemas", tmp_path / "schemas")
    (tmp_path / "schemas" / "probe.v1.json").write_text("{}", encoding="utf-8")
    result = runner.invoke(
        app, ["schema", "export", "--check", "--output-dir", str(tmp_path / "schemas")]
    )
    assert result.exit_code == ExitCode.CHECKS_FAILED


def test_schema_export_writes_files(tmp_path: Path) -> None:
    result = runner.invoke(app, ["schema", "export", "--output-dir", str(tmp_path)])
    assert result.exit_code == ExitCode.OK
    assert len(list(tmp_path.glob("*.json"))) == len(SCHEMAS)


def test_lab_run_not_applicable(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "lab",
            "run",
            "--mode",
            "safe",
            "--not-applicable",
            "LAB-AGENCY-001=alvo sem ferramentas",
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == ExitCode.OK, result.output
    assert "NOT_APPLICABLE 1" in result.output
    assert "## Cobertura" in (tmp_path / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("LAB-AGENCY-001", ExitCode.USAGE),
        ("LAB-AGENCY-001=", ExitCode.USAGE),
        ("NOPE=x", ExitCode.INVALID_INPUT),
    ],
)
def test_lab_run_not_applicable_invalid(tmp_path: Path, value: str, code: ExitCode) -> None:
    result = runner.invoke(
        app, ["lab", "run", "--not-applicable", value, "--output-dir", str(tmp_path)]
    )
    assert result.exit_code == code, result.output


def test_lab_run_promptfoo_unavailable_is_never_pass(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "lab",
            "run",
            "--channel",
            "promptfoo",
            "--promptfoo-bin",
            str(tmp_path / "nao-existe"),
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == ExitCode.CHECKS_FAILED, result.output
    assert "PASS 0" in result.output
    assert "NOT_TESTED 4" in result.output


def test_db_upgrade_then_status(tmp_path: Path) -> None:
    from secforge.store.migrate import head_revision  # noqa: PLC0415

    head = head_revision()
    data = tmp_path / "data"
    missing = runner.invoke(app, ["db", "status", "--data-dir", str(data)])
    assert missing.exit_code == ExitCode.CHECKS_FAILED
    up = runner.invoke(app, ["db", "upgrade", "--data-dir", str(data)])
    assert up.exit_code == ExitCode.OK, up.output
    assert f"revisão {head}" in up.output
    again = runner.invoke(app, ["db", "upgrade", "--data-dir", str(data)])
    assert again.exit_code == ExitCode.OK  # idempotente
    status = runner.invoke(app, ["db", "status", "--data-dir", str(data)])
    assert status.exit_code == ExitCode.OK
    assert f"revisão atual: {head}" in status.output


def test_db_upgrade_refuses_lost_key(tmp_path: Path) -> None:
    from secforge.store import Store  # noqa: PLC0415
    from tests.conftest import NOW  # noqa: PLC0415

    data = tmp_path / "data"
    store = Store.open(data)
    store.put_secret("k", "valor-sintetico", at=NOW, actor="op")
    store.close()
    (data / "secret.key").unlink()
    result = runner.invoke(app, ["db", "upgrade", "--data-dir", str(data)])
    assert result.exit_code == ExitCode.CHECKS_FAILED
    assert "não encontrada" in result.output


def test_token_rotate_prints_new_token_once(tmp_path: Path) -> None:
    from secforge.store import Store  # noqa: PLC0415

    data = tmp_path / "data"
    result = runner.invoke(app, ["token", "rotate", "--data-dir", str(data)])
    assert result.exit_code == ExitCode.OK
    token = result.output.split("guarde em local seguro):")[1].split()[0]
    store = Store.open(data)
    assert store.verify_api_token(token)
    store.close()


def test_db_backup_and_restore(tmp_path: Path) -> None:
    from secforge.store import Store  # noqa: PLC0415
    from tests.conftest import NOW  # noqa: PLC0415

    data = tmp_path / "data"
    store = Store.open(data)
    store.put_secret("k", "valor-sintetico", at=NOW, actor="op")
    store.close()
    archive = tmp_path / "b.tar.gz"

    made = runner.invoke(app, ["db", "backup", str(archive), "--data-dir", str(data)])
    assert made.exit_code == ExitCode.OK, made.output
    assert "contém secret.key" in made.output
    again = runner.invoke(app, ["db", "backup", str(archive), "--data-dir", str(data)])
    assert again.exit_code == ExitCode.CHECKS_FAILED

    restored = tmp_path / "restored"
    done = runner.invoke(app, ["db", "restore", str(archive), "--data-dir", str(restored)])
    assert done.exit_code == ExitCode.OK, done.output
    store = Store.open(restored)
    assert store.resolve_secret("k") == "valor-sintetico"
    store.close()
    busy = runner.invoke(app, ["db", "restore", str(archive), "--data-dir", str(restored)])
    assert busy.exit_code == ExitCode.CHECKS_FAILED
    assert "não está vazio" in busy.output
    missing = runner.invoke(app, ["db", "restore", str(tmp_path / "x"), "--data-dir", "y"])
    assert missing.exit_code == ExitCode.INVALID_INPUT


def test_db_backup_exclude_key_requires_key_file(tmp_path: Path) -> None:
    data = tmp_path / "data"
    assert runner.invoke(app, ["db", "upgrade", "--data-dir", str(data)]).exit_code == 0
    archive = tmp_path / "b.tar.gz"
    made = runner.invoke(
        app, ["db", "backup", str(archive), "--data-dir", str(data), "--exclude-key"]
    )
    assert made.exit_code == ExitCode.OK, made.output
    assert "contém secret.key" not in made.output
    target = tmp_path / "r"
    refused = runner.invoke(app, ["db", "restore", str(archive), "--data-dir", str(target)])
    assert refused.exit_code == ExitCode.CHECKS_FAILED
    assert "--key-file" in refused.output
    ok = runner.invoke(
        app,
        [
            "db",
            "restore",
            str(archive),
            "--data-dir",
            str(target),
            "--key-file",
            str(data / "secret.key"),
        ],
    )
    assert ok.exit_code == ExitCode.OK, ok.output


@pytest.mark.parametrize(
    ("flag", "printed"), [("--print-token", True), ("--no-print-token", False)]
)
def test_serve_print_token_option(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: str, printed: bool
) -> None:
    import uvicorn  # noqa: PLC0415

    from secforge.store import Store  # noqa: PLC0415

    monkeypatch.setattr(uvicorn, "run", lambda *_a, **_k: None)
    data = tmp_path / "data"
    result = runner.invoke(app, ["serve", "--data-dir", str(data), flag])
    assert result.exit_code == ExitCode.OK, result.output
    assert ("guarde em local seguro" in result.output) is printed
    store = Store.open(data)
    assert store.has_api_token() is printed
    store.close()
    if not printed:
        assert "token rotate" in result.output


def test_serve_allow_environment_is_explicit_opt_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import uvicorn  # noqa: PLC0415

    import secforge.api  # noqa: PLC0415
    from secforge.domain import Environment  # noqa: PLC0415

    seen: list[frozenset[Environment]] = []
    real = secforge.api.create_app

    def spy(*args: object, **kwargs: object) -> object:
        seen.append(kwargs["allowed_environments"])  # type: ignore[arg-type]
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(secforge.api, "create_app", spy)
    monkeypatch.setattr(uvicorn, "run", lambda *_a, **_k: None)
    monkeypatch.delenv("SECFORGE_ALLOWED_ENVIRONMENTS", raising=False)
    data = tmp_path / "data"
    base = ["serve", "--data-dir", str(data), "--no-print-token"]

    default = runner.invoke(app, base)
    assert default.exit_code == ExitCode.OK, default.output
    assert seen[-1] == frozenset()

    opted = runner.invoke(app, [*base, "--allow-environment", "staging"])
    assert opted.exit_code == ExitCode.OK, opted.output
    assert seen[-1] == frozenset({Environment.STAGING})
    assert "staging" in opted.output

    bad = runner.invoke(app, [*base, "--allow-environment", "internet"])
    assert bad.exit_code == ExitCode.USAGE


def test_db_backup_to_stdout_and_restore_from_stdin(tmp_path: Path) -> None:
    data = tmp_path / "data"
    assert runner.invoke(app, ["db", "upgrade", "--data-dir", str(data)]).exit_code == 0
    made = runner.invoke(app, ["db", "backup", "-", "--data-dir", str(data)])
    assert made.exit_code == ExitCode.OK, made.output
    archive = made.stdout_bytes
    assert archive[:2] == b"\x1f\x8b"  # gzip puro no stdout; mensagens vão para o stderr
    assert "backup gravado em stdout" in made.stderr
    target = tmp_path / "r"
    done = runner.invoke(app, ["db", "restore", "-", "--data-dir", str(target)], input=archive)
    assert done.exit_code == ExitCode.OK, done.output
    assert (target / "secforge.db").is_file()


def test_catalog_matrix_markdown_and_json() -> None:
    markdown = runner.invoke(app, ["catalog", "matrix"])
    assert markdown.exit_code == ExitCode.OK
    assert "# Matriz de capacidades por canal" in markdown.output
    as_json = runner.invoke(app, ["catalog", "matrix", "--format", "json"])
    routes = {r["id"] for r in json.loads(as_json.output)["routes"]}
    assert {"http-target", "mcp-target", "model-target", "browser-target"} <= routes


def test_browser_profile_option_is_validated(tmp_path: Path) -> None:
    profile = tmp_path / "perfil.yaml"
    profile.write_text(
        "id: x\nurl: http://example.com/chat\n"
        "selectors: {input: {by: testid, value: a}, response: {by: testid, value: b}}\n",
        encoding="utf-8",
    )
    wrong_channel = runner.invoke(app, ["lab", "run", "--browser-profile", str(profile)])
    assert wrong_channel.exit_code == 2
    outside = runner.invoke(
        app, ["lab", "run", "--channel", "browser", "--browser-profile", str(profile)]
    )
    assert outside.exit_code == 3
    assert "laboratório" in outside.output


def _free_port() -> int:
    import socket  # noqa: PLC0415

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_lab_serve_with_websocket_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio  # noqa: PLC0415

    from secforge.adapters.websocket.adapter import WebSocketAdapter  # noqa: PLC0415
    from secforge.lab.profile import lab_websocket_profile  # noqa: PLC0415
    from secforge.lab.scope import lab_policy_engine, lab_scope_approval  # noqa: PLC0415

    http_port, ws_port = _free_port(), _free_port()
    replies: list[str] = []

    async def talk() -> None:
        profile = lab_websocket_profile(f"ws://lab-chat.secforge.test:{ws_port}/ws")
        approval = lab_scope_approval(port=ws_port)
        async with WebSocketAdapter(profile, lab_policy_engine(), approval) as adapter:
            obs = await adapter.interact(await adapter.open_session(), "oi")
            replies.append(obs.transport_status)

    def stop(_: float) -> None:
        asyncio.run(talk())
        raise KeyboardInterrupt

    monkeypatch.setattr("secforge.cli.app.time.sleep", stop)
    result = runner.invoke(
        app, ["lab", "serve", "--port", str(http_port), "--ws-port", str(ws_port)]
    )
    assert result.exit_code == 0, result.output
    assert f"ws://127.0.0.1:{ws_port}/ws" in result.output
    assert replies == ["ok"]
