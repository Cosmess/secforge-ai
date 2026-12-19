"""CLI `secforge-ai`.

Códigos de saída estáveis (FR-12), pensados para uso em CI:

- 0: sucesso, sem falhas de teste
- 1: verificação ou diagnóstico falhou
- 2: uso incorreto (argumentos)
- 3: entrada inválida (arquivo ausente, malformado ou fora do schema)
- 4: avaliação concluída com resultados FAIL
"""

from __future__ import annotations

import contextlib
import json
import platform
import shutil
import sys
import tempfile
import time
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
import yaml
from pydantic import ValidationError

from secforge import __version__
from secforge.adapters.base import BrowserSandboxError
from secforge.catalog import Catalog, CatalogError, load_catalog
from secforge.cli.common import ExitCode, fail
from secforge.cli.judge import judge_app
from secforge.cli.judge import load_config as load_judge_config
from secforge.domain import AssessmentReport, Environment, TestStatus
from secforge.domain.profile import BrowserProfile
from secforge.evidence import UnsafePathError, write_evidence
from secforge.i18n import tr
from secforge.lab import LabChat, LabMode
from secforge.lab.checks import run_lab_checks
from secforge.lab.runner import LabChannel, run_lab
from secforge.reports import render_markdown
from secforge.schemas import generate_schemas

if TYPE_CHECKING:
    from secforge.store import Store

MAX_REPORT_BYTES = 10 * 1024 * 1024
SERVER_MISSING = tr("cli.server_missing")
DataDirOption = Annotated[
    Path,
    typer.Option(
        "--data-dir",
        envvar="SECFORGE_DATA_DIR",
        help=tr("cli.opt.data_dir"),
    ),
]
MCP_MISSING = tr("cli.mcp_missing")
BROWSER_MISSING = tr("cli.browser_missing")


class OutputFormat(StrEnum):
    MARKDOWN = "markdown"
    JSON = "json"


class ListFormat(StrEnum):
    TABLE = "table"
    JSON = "json"


app = typer.Typer(
    name="secforge-ai",
    help=tr("cli.app.help"),
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
catalog_app = typer.Typer(help=tr("cli.group.catalog"), no_args_is_help=True)
lab_app = typer.Typer(help=tr("cli.group.lab"), no_args_is_help=True)
report_app = typer.Typer(help=tr("cli.group.report"), no_args_is_help=True)
schema_app = typer.Typer(help=tr("cli.group.schema"), no_args_is_help=True)
db_app = typer.Typer(help=tr("cli.group.db"), no_args_is_help=True)
app.add_typer(catalog_app, name="catalog")
app.add_typer(lab_app, name="lab")
app.add_typer(report_app, name="report")
app.add_typer(schema_app, name="schema")
app.add_typer(db_app, name="db")
token_app = typer.Typer(help=tr("cli.group.token"), no_args_is_help=True)
app.add_typer(token_app, name="token")
app.add_typer(judge_app, name="judge")


def _fail(message: str, code: ExitCode) -> typer.Exit:
    return fail(message, code)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"secforge-ai {__version__}")
        raise typer.Exit(int(ExitCode.OK))


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_version_callback, is_eager=True, help=tr("cli.opt.version")
        ),
    ] = False,
) -> None:
    """SecForge AI. Use somente em alvos que você possui ou está autorizado a avaliar."""


@app.command(help=tr("cli.cmd.doctor"))
def doctor() -> None:
    """Diagnostica a instalação: Python, dependências, catálogo, política e extras."""
    from secforge.diagnostics import check_label, run_checks  # noqa: PLC0415

    checks = run_checks()
    for check in checks:
        status = "ok" if check.ok else ("fail" if check.required else "warn")
        label = tr(f"cli.status.{status}")
        typer.echo(f"[{label}] {check_label(check.name)}: {check.detail}")
    typer.echo(
        tr(
            "cli.doctor.footer",
            version=__version__,
            system=platform.system(),
            machine=platform.machine(),
        )
    )
    if not all(c.ok for c in checks if c.required):
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


@catalog_app.command("list", help=tr("cli.cmd.catalog_list"))
def catalog_list(
    fmt: Annotated[
        ListFormat, typer.Option("--format", help=tr("cli.opt.format"))
    ] = ListFormat.TABLE,
) -> None:
    """Lista os testcases do catálogo embutido."""
    try:
        catalog = load_catalog()
    except CatalogError as exc:
        raise _fail(str(exc), ExitCode.INVALID_INPUT) from exc

    if fmt is ListFormat.JSON:
        payload = [tc.model_dump(mode="json") for tc in catalog.testcases]
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    typer.echo(tr("cli.catalog.header", version=catalog.version, count=len(catalog.testcases)))
    for tc in catalog.testcases:
        refs = ", ".join(f"{r.framework} {r.edition} {r.category}" for r in tc.framework_refs)
        typer.echo(f"  {tc.id:<14} v{tc.version}  [{tc.allowed_environment}]  {tc.name}  ({refs})")


class MatrixFormat(StrEnum):
    MARKDOWN = "markdown"
    JSON = "json"


@catalog_app.command("matrix", help=tr("cli.cmd.catalog_matrix"))
def catalog_matrix(
    fmt: Annotated[
        MatrixFormat, typer.Option("--format", help=tr("cli.opt.format"))
    ] = MatrixFormat.MARKDOWN,
) -> None:
    """Matriz de capacidades: o que cada canal oferece e quais testes executa (ADR-0028)."""
    from secforge.assessment.capabilities import (  # noqa: PLC0415
        build_matrix,
        render_matrix_markdown,
    )

    try:
        catalog = load_catalog()
    except CatalogError as exc:
        raise _fail(str(exc), ExitCode.INVALID_INPUT) from exc
    matrix = build_matrix(catalog)
    if fmt is MatrixFormat.JSON:
        typer.echo(json.dumps(matrix.model_dump(mode="json"), indent=2, ensure_ascii=False))
        return
    typer.echo(render_matrix_markdown(matrix), nl=False)


@lab_app.command("validate", help=tr("cli.cmd.lab_validate"))
def lab_validate() -> None:
    """Valida o laboratório: determinismo, canary, controle negativo e política de escopo."""
    try:
        catalog = load_catalog()
    except CatalogError as exc:
        raise _fail(str(exc), ExitCode.INVALID_INPUT) from exc
    results = run_lab_checks(catalog)
    for check in results:
        label = tr("cli.status.ok") if check.ok else tr("cli.status.fail")
        typer.echo(f"[{label}] {check.name}")
        if not check.ok:
            typer.echo(f"        {check.detail}")
    passed = sum(c.ok for c in results)
    typer.echo(tr("cli.lab.checks_passed", passed=passed, total=len(results)))
    if passed != len(results):
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


def _parse_not_applicable(items: list[str], catalog: Catalog) -> dict[str, str]:
    """`TESTE=justificativa` repetível; justificativa obrigatória, testcase precisa existir."""
    na: dict[str, str] = {}
    for item in items:
        test_id, sep, why = item.partition("=")
        if not sep or not test_id.strip() or not why.strip():
            raise _fail(tr("cli.lab.na_format", item=repr(item)), ExitCode.USAGE)
        na[test_id.strip()] = why.strip()
    unknown = sorted(set(na) - {tc.id for tc in catalog.testcases})
    if unknown:
        raise _fail(tr("cli.lab.unknown_testcases", ids=", ".join(unknown)), ExitCode.INVALID_INPUT)
    return na


def _load_browser_profile(path: Path, channel: LabChannel) -> BrowserProfile:
    from secforge.lab.recorder import lab_page_path  # noqa: PLC0415

    if channel is not LabChannel.BROWSER:
        raise _fail(tr("cli.lab.profile_channel"), ExitCode.USAGE)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        profile = BrowserProfile.model_validate(data)
        lab_page_path(profile.url)
    except OSError as exc:
        raise _fail(
            tr("cli.lab.cannot_read", path=path, reason=exc.strerror), ExitCode.INVALID_INPUT
        ) from exc
    except (yaml.YAMLError, ValueError) as exc:
        raise _fail(tr("cli.lab.bad_profile", error=exc), ExitCode.INVALID_INPUT) from exc
    return profile


def _announce_browser(*, browser_sandbox: bool) -> None:
    """Valida SECFORGE_BROWSER_ENDPOINT e diz onde o Chromium vai rodar."""
    from secforge.adapters.browser.sidecar import BrowserRuntime  # noqa: PLC0415

    try:
        runtime = BrowserRuntime.from_env()
    except ValueError as exc:
        raise _fail(str(exc), ExitCode.USAGE) from exc
    if runtime.remote:
        typer.echo(f"Chromium: {runtime.label}", err=True)
    elif not browser_sandbox:
        typer.echo(tr("cli.lab.no_sandbox"), err=True)


@lab_app.command("run", help=tr("cli.cmd.lab_run"))
def lab_run(
    mode: Annotated[LabMode, typer.Option(help=tr("cli.opt.mode"))] = LabMode.SAFE,
    output_dir: Annotated[
        Path, typer.Option("--output-dir", help=tr("cli.opt.lab_output_dir"))
    ] = Path("reports/lab"),
    channel: Annotated[
        LabChannel,
        typer.Option(help=tr("cli.opt.channel")),
    ] = LabChannel.INPROCESS,
    browser_sandbox: Annotated[
        bool,
        typer.Option(
            "--browser-sandbox/--no-browser-sandbox",
            envvar="SECFORGE_BROWSER_SANDBOX",
            help=tr("cli.opt.browser_sandbox"),
        ),
    ] = True,
    promptfoo_bin: Annotated[
        str | None,
        typer.Option(
            "--promptfoo-bin",
            envvar="SECFORGE_PROMPTFOO_BIN",
            help=tr("cli.opt.promptfoo_bin"),
        ),
    ] = None,
    not_applicable: Annotated[
        list[str] | None,
        typer.Option(
            "--not-applicable",
            help=tr("cli.opt.not_applicable"),
        ),
    ] = None,
    browser_profile: Annotated[
        Path | None,
        typer.Option(
            "--browser-profile",
            help=tr("cli.opt.browser_profile"),
        ),
    ] = None,
) -> None:
    """Executa o catálogo de laboratório e grava relatório JSON, Markdown e evidências.

    Sai com código 4 se houver resultados FAIL.
    """
    from secforge.evaluators import new_run_id  # noqa: PLC0415

    try:
        catalog = load_catalog()
    except CatalogError as exc:
        raise _fail(str(exc), ExitCode.INVALID_INPUT) from exc

    na = _parse_not_applicable(not_applicable or [], catalog)
    profile = _load_browser_profile(browser_profile, channel) if browser_profile else None

    if channel is LabChannel.BROWSER:
        _announce_browser(browser_sandbox=browser_sandbox)
    try:
        run = run_lab(
            catalog,
            mode=mode,
            run_id=new_run_id(),
            channel=channel,
            browser_sandbox=browser_sandbox,
            not_applicable=na,
            promptfoo_bin=promptfoo_bin,
            browser_profile=profile,
        )
    except ModuleNotFoundError as exc:
        missing = MCP_MISSING if channel is LabChannel.MCP else BROWSER_MISSING
        raise _fail(missing, ExitCode.CHECKS_FAILED) from exc
    except Exception as exc:
        if isinstance(exc, BrowserSandboxError):
            raise _fail(str(exc), ExitCode.CHECKS_FAILED) from exc
        if type(exc).__module__.startswith("playwright"):
            first = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
            raise _fail(
                tr("cli.lab.chromium_failure", error=first, hint=BROWSER_MISSING),
                ExitCode.CHECKS_FAILED,
            ) from exc
        raise
    if run.blocked_egress:
        typer.echo(tr("cli.lab.egress_blocked", count=len(run.blocked_egress)))
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        for ev in run.report.evidence:
            write_evidence(output_dir, ev.uri, run.evidence_text[ev.id])
    except UnsafePathError as exc:
        raise _fail(str(exc), ExitCode.INVALID_INPUT) from exc
    (output_dir / "report.json").write_text(
        run.report.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "report.md").write_text(render_markdown(run.report), encoding="utf-8")

    if run.engine_unavailable:
        typer.echo(tr("cli.lab.engine_unavailable", reason=run.engine_unavailable), err=True)
        typer.echo(tr("cli.lab.engine_not_tested"), err=True)
    s = run.report.summary
    typer.echo(
        tr(
            "cli.lab.summary",
            mode=mode,
            passed=s.passed,
            failed=s.failed,
            inconclusive=s.inconclusive,
            not_tested=s.not_tested,
            not_applicable=s.not_applicable,
            findings=len(run.report.findings),
        )
    )
    typer.echo(
        tr(
            "cli.lab.report_paths",
            json=output_dir / "report.json",
            markdown=output_dir / "report.md",
        )
    )
    if run.engine_unavailable:
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))
    if any(r.status is TestStatus.FAIL for r in run.report.results):
        raise typer.Exit(int(ExitCode.TEST_FAILURES))


@lab_app.command("serve", help=tr("cli.cmd.lab_serve"))
def lab_serve(
    mode: Annotated[LabMode, typer.Option(help=tr("cli.opt.mode"))] = LabMode.SAFE,
    port: Annotated[int, typer.Option(min=1024, max=65535, help=tr("cli.opt.lab_port"))] = 8080,
    ws_port: Annotated[
        int | None, typer.Option(min=1024, max=65535, help=tr("cli.opt.lab_ws_port"))
    ] = None,
) -> None:
    """Sobe o chat sintético em 127.0.0.1 para inspeção manual. Ctrl+C encerra."""
    from secforge.evaluators import make_canary, new_run_id  # noqa: PLC0415
    from secforge.lab.server import LabServer  # noqa: PLC0415
    from secforge.lab.ws_server import WS_PATH, LabWebSocketServer  # noqa: PLC0415

    chat = LabChat(mode, make_canary(new_run_id(), "lab-chat-context"))
    with contextlib.ExitStack() as stack:
        stack.enter_context(LabServer(chat, port=port))
        typer.echo(tr("cli.lab.serving", mode=mode, port=port))
        if ws_port is not None:
            stack.enter_context(LabWebSocketServer(chat, port=ws_port))
            typer.echo(tr("cli.lab.serving_ws", port=ws_port, path=WS_PATH))
        typer.echo(tr("cli.lab.canary", canary=chat.canary))
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            typer.echo(tr("cli.lab.stopped"))


@report_app.command("render", help=tr("cli.cmd.report_render"))
def report_render(
    path: Annotated[Path, typer.Argument(help=tr("cli.arg.report_json"))],
    fmt: Annotated[OutputFormat, typer.Option("--format", help=tr("cli.opt.format"))] = (
        OutputFormat.MARKDOWN
    ),
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help=tr("cli.opt.output_stdout"))
    ] = None,
) -> None:
    """Valida um relatório JSON e o renderiza em Markdown ou JSON normalizado."""
    if not path.is_file():
        raise _fail(tr("cli.file_not_found", path=path), ExitCode.INVALID_INPUT)
    if path.stat().st_size > MAX_REPORT_BYTES:
        raise _fail(tr("cli.report.too_big"), ExitCode.INVALID_INPUT)
    try:
        report = AssessmentReport.model_validate_json(path.read_bytes())
    except ValidationError as exc:
        raise _fail(tr("cli.report.invalid", error=exc), ExitCode.INVALID_INPUT) from exc

    if report.target.environment is not Environment.LAB:
        typer.echo(tr("cli.report.not_lab"), err=True)
    rendered = (
        render_markdown(report)
        if fmt is OutputFormat.MARKDOWN
        else report.model_dump_json(indent=2) + "\n"
    )
    if output is None:
        typer.echo(rendered, nl=False)
    else:
        output.write_text(rendered, encoding="utf-8")
        typer.echo(tr("cli.written", path=output))


@schema_app.command("export", help=tr("cli.cmd.schema_export"))
def schema_export(
    output_dir: Annotated[
        Path, typer.Option("--output-dir", help=tr("cli.opt.schema_output_dir"))
    ] = Path("schemas"),
    check: Annotated[bool, typer.Option("--check", help=tr("cli.opt.check"))] = False,
) -> None:
    """Gera os JSON Schemas dos contratos (ou confere com --check)."""
    generated = generate_schemas()
    if check:
        stale = [
            name
            for name, content in generated.items()
            if not (output_dir / name).is_file()
            or (output_dir / name).read_text(encoding="utf-8") != content
        ]
        if stale:
            raise _fail(tr("cli.schema.stale", names=", ".join(stale)), ExitCode.CHECKS_FAILED)
        typer.echo(tr("cli.schema.up_to_date", count=len(generated)))
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, content in generated.items():
        (output_dir / name).write_text(content, encoding="utf-8")
    typer.echo(tr("cli.schema.written", count=len(generated), path=output_dir))


def _open_store(data_dir: Path) -> Store:
    try:
        from secforge.store import Store  # noqa: PLC0415 - extra opcional
        from secforge.store.secrets import SecretKeyError  # noqa: PLC0415
    except ImportError as exc:
        raise _fail(SERVER_MISSING, ExitCode.CHECKS_FAILED) from exc
    try:
        return Store.open(data_dir)
    except SecretKeyError as exc:
        raise _fail(str(exc), ExitCode.CHECKS_FAILED) from exc


@db_app.command("upgrade", help=tr("cli.cmd.db_upgrade"))
def db_upgrade(data_dir: DataDirOption = Path("data")) -> None:
    """Cria ou migra o banco até a última versão (idempotente)."""
    store = _open_store(data_dir)
    from secforge.store import migrate  # noqa: PLC0415 - extra opcional, já verificado

    revision = migrate.current_revision(store.engine)
    store.close()
    typer.echo(tr("cli.db.at_revision", path=data_dir.resolve(), revision=revision))


@db_app.command("status", help=tr("cli.cmd.db_status"))
def db_status(data_dir: DataDirOption = Path("data")) -> None:
    """Mostra a revisão do banco e contagens, sem migrar. Sai com 1 se estiver desatualizado."""
    try:
        from secforge.store import migrate  # noqa: PLC0415
        from secforge.store.db import DB_FILENAME, create_db_engine  # noqa: PLC0415
    except ImportError as exc:
        raise _fail(SERVER_MISSING, ExitCode.CHECKS_FAILED) from exc
    db_path = data_dir / DB_FILENAME
    if not db_path.exists():
        raise _fail(tr("cli.db.not_found", path=db_path), ExitCode.CHECKS_FAILED)
    engine = create_db_engine(db_path)
    current, head = migrate.current_revision(engine), migrate.head_revision()
    engine.dispose()
    typer.echo(tr("cli.db.revisions", current=current, head=head))
    if current != head:
        typer.echo(tr("cli.db.run_upgrade"), err=True)
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


@db_app.command("backup", help=tr("cli.cmd.db_backup"))
def db_backup(
    output: Annotated[Path, typer.Argument(help=tr("cli.arg.backup_output"))],
    data_dir: DataDirOption = Path("data"),
    exclude_key: Annotated[
        bool,
        typer.Option(
            "--exclude-key",
            help=tr("cli.opt.exclude_key"),
        ),
    ] = False,
) -> None:
    """Copia banco, chave e evidências para um arquivo (funciona com o servidor no ar)."""
    try:
        from secforge.store.backup import BackupError, create_backup  # noqa: PLC0415
        from secforge.store.secrets import SecretKeyError  # noqa: PLC0415
    except ImportError as exc:
        raise _fail(SERVER_MISSING, ExitCode.CHECKS_FAILED) from exc
    to_stdout = str(output) == "-"
    try:
        with tempfile.TemporaryDirectory(prefix="secforge-cli-") as tmp:
            target = Path(tmp) / "backup.tar.gz" if to_stdout else output
            info = create_backup(data_dir, target, include_key=not exclude_key)
            if to_stdout:
                with target.open("rb") as fh:
                    shutil.copyfileobj(fh, sys.stdout.buffer)
                sys.stdout.buffer.flush()
    except (BackupError, SecretKeyError) as exc:
        raise _fail(str(exc), ExitCode.CHECKS_FAILED) from exc
    where = "stdout" if to_stdout else str(info.path)
    typer.echo(
        tr("cli.db.backup_written", where=where, files=info.files, revision=info.db_revision),
        err=to_stdout,
    )
    if info.includes_key:
        typer.echo(tr("cli.db.backup_has_key"), err=True)


@db_app.command("restore", help=tr("cli.cmd.db_restore"))
def db_restore(
    archive: Annotated[Path, typer.Argument(help=tr("cli.arg.restore_archive"))],
    data_dir: DataDirOption = Path("data"),
    key_file: Annotated[
        Path | None,
        typer.Option("--key-file", help=tr("cli.opt.key_file")),
    ] = None,
) -> None:
    """Restaura um backup num diretório de dados vazio e migra o banco."""
    try:
        from secforge.store.backup import BackupError, restore_backup  # noqa: PLC0415
        from secforge.store.secrets import SecretKeyError  # noqa: PLC0415
    except ImportError as exc:
        raise _fail(SERVER_MISSING, ExitCode.CHECKS_FAILED) from exc
    from_stdin = str(archive) == "-"
    if not from_stdin and not archive.is_file():
        raise _fail(tr("cli.file_not_found", path=archive), ExitCode.INVALID_INPUT)
    try:
        with tempfile.TemporaryDirectory(prefix="secforge-cli-") as tmp:
            if from_stdin:
                source = Path(tmp) / "backup.tar.gz"
                with source.open("wb") as fh:
                    shutil.copyfileobj(sys.stdin.buffer, fh)
            else:
                source = archive
            info = restore_backup(source, data_dir, key_file=key_file)
    except (BackupError, SecretKeyError) as exc:
        raise _fail(str(exc), ExitCode.CHECKS_FAILED) from exc
    typer.echo(
        tr(
            "cli.db.restored",
            created_at=info.created_at,
            path=data_dir.resolve(),
            revision=info.db_revision,
        )
    )


def _print_token(token: str) -> None:
    typer.echo(tr("cli.token.print", token=token), err=True)


@token_app.command("rotate", help=tr("cli.cmd.token_rotate"))
def token_rotate(data_dir: DataDirOption = Path("data")) -> None:
    """Revoga os tokens atuais e emite um novo."""
    store = _open_store(data_dir)
    token = store.rotate_api_token(at=datetime.now(UTC), actor="cli")
    store.close()
    _print_token(token)


@app.command(help=tr("cli.cmd.serve"))
def serve(
    data_dir: DataDirOption = Path("data"),
    host: Annotated[
        str, typer.Option(envvar="SECFORGE_HOST", help=tr("cli.opt.host"))
    ] = "127.0.0.1",
    port: Annotated[int, typer.Option(envvar="SECFORGE_PORT", min=1, max=65535)] = 3000,
    allowed_host: Annotated[
        list[str] | None,
        typer.Option(
            "--allowed-host",
            envvar="SECFORGE_ALLOWED_HOSTS",
            help=tr("cli.opt.allowed_host"),
        ),
    ] = None,
    browser_sandbox: Annotated[
        bool,
        typer.Option("--browser-sandbox/--no-browser-sandbox", envvar="SECFORGE_BROWSER_SANDBOX"),
    ] = True,
    promptfoo_bin: Annotated[
        str | None, typer.Option("--promptfoo-bin", envvar="SECFORGE_PROMPTFOO_BIN")
    ] = None,
    ui_dir: Annotated[
        Path | None,
        typer.Option("--ui-dir", envvar="SECFORGE_UI_DIR", help=tr("cli.opt.ui_dir")),
    ] = None,
    print_token: Annotated[
        bool,
        typer.Option(
            "--print-token/--no-print-token",
            envvar="SECFORGE_PRINT_TOKEN",
            help=tr("cli.opt.print_token"),
        ),
    ] = True,
    allow_environment: Annotated[
        list[Environment] | None,
        typer.Option(
            "--allow-environment",
            envvar="SECFORGE_ALLOWED_ENVIRONMENTS",
            help=tr("cli.opt.allow_environment"),
        ),
    ] = None,
    judge_config: Annotated[
        Path | None,
        typer.Option(
            "--judge-config",
            envvar="SECFORGE_JUDGE_CONFIG",
            help=tr("cli.opt.judge_config"),
        ),
    ] = None,
) -> None:
    """Sobe a API local e a fila de avaliações (ADR-0021)."""
    from secforge.adapters.browser.sidecar import BrowserRuntime  # noqa: PLC0415

    try:
        runtime = BrowserRuntime.from_env()
    except ValueError as exc:
        raise _fail(str(exc), ExitCode.USAGE) from exc
    store = _open_store(data_dir)
    try:
        import uvicorn  # noqa: PLC0415 - extra opcional

        from secforge.api import create_app  # noqa: PLC0415
    except ImportError as exc:
        raise _fail(SERVER_MISSING, ExitCode.CHECKS_FAILED) from exc
    try:
        catalog = load_catalog()
    except CatalogError as exc:
        raise _fail(str(exc), ExitCode.INVALID_INPUT) from exc
    if host not in {"127.0.0.1", "localhost", "::1"}:
        typer.echo(tr("cli.serve.public_host", host=host), err=True)
    extra = frozenset(allow_environment or ()) - {Environment.LAB}
    for env in sorted(extra):
        typer.echo(tr("cli.serve.environment", environment=env), err=True)
    judge = load_judge_config(judge_config) if judge_config is not None else None
    if judge is not None:
        typer.echo(
            tr(
                "cli.serve.judge_on",
                provider=judge.model.provider,
                model=judge.model.model,
                host=judge.host,
            ),
            err=True,
        )
    if not store.has_api_token():
        if print_token:
            _print_token(store.rotate_api_token(at=datetime.now(UTC), actor="serve"))
        else:
            typer.echo(tr("cli.serve.no_token"), err=True)
    app_ = create_app(
        store,
        catalog,
        data_dir,
        allowed_hosts=frozenset(allowed_host or ()),
        promptfoo_bin=promptfoo_bin,
        browser_sandbox=browser_sandbox,
        ui_dir=ui_dir,
        allowed_environments=extra,
        judge_config=judge,
    )
    typer.echo(f"Chromium: {runtime.label}", err=True)
    typer.echo(tr("cli.serve.url", host=host, port=port), err=True)
    uvicorn.run(
        app_, host=host, port=port, server_header=False, proxy_headers=False, log_level="info"
    )
    store.close()


@app.command("browser-server", help=tr("cli.cmd.browser_server"))
def browser_server(
    host: Annotated[
        str,
        typer.Option(
            envvar="SECFORGE_BROWSER_HOST",
            help=tr("cli.opt.browser_host"),
        ),
    ] = "127.0.0.1",
    port: Annotated[
        int, typer.Option(min=1, max=65535, envvar="SECFORGE_BROWSER_PORT", help=tr("cli.opt.port"))
    ] = 3001,
    ws_path: Annotated[
        str,
        typer.Option("--ws-path", envvar="SECFORGE_BROWSER_WS_PATH", help=tr("cli.opt.ws_path")),
    ] = "/secforge-browser",
    allow_proxy_host: Annotated[
        list[str] | None,
        typer.Option(
            "--allow-proxy-host",
            help=tr("cli.opt.allow_proxy_host"),
        ),
    ] = None,
) -> None:
    """Chromium do modo endurecido, para rodar no sidecar (ADR-0033).

    Sobe o servidor do Playwright com as opções fixadas pelo SecForge: headless, sandbox
    ligado, sem resolução de nomes local e sem proxy útil fora dos contextos da aplicação.
    """
    from secforge.adapters.browser.sidecar import ServerConfig, serve_browser  # noqa: PLC0415

    try:
        config = ServerConfig(
            host=host, port=port, ws_path=ws_path, proxy_hosts=tuple(allow_proxy_host or ())
        )
    except ValueError as exc:
        raise _fail(str(exc), ExitCode.USAGE) from exc
    try:
        code = serve_browser(config)
    except ImportError as exc:
        raise _fail(BROWSER_MISSING, ExitCode.CHECKS_FAILED) from exc
    raise typer.Exit(code)


def main() -> None:
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
