"""CLI `secforge-ai`.

Códigos de saída estáveis (FR-12), pensados para uso em CI:

- 0: sucesso, sem falhas de teste
- 1: verificação ou diagnóstico falhou
- 2: uso incorreto (argumentos)
- 3: entrada inválida (arquivo ausente, malformado ou fora do schema)
- 4: avaliação concluída com resultados FAIL
"""

from __future__ import annotations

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
from secforge.lab import LabChat, LabMode
from secforge.lab.checks import run_lab_checks
from secforge.lab.runner import LabChannel, run_lab
from secforge.reports import render_markdown
from secforge.schemas import generate_schemas

if TYPE_CHECKING:
    from secforge.store import Store

MAX_REPORT_BYTES = 10 * 1024 * 1024
SERVER_MISSING = "a plataforma local exige o extra 'server': pip install 'secforge-ai[server]'"
DataDirOption = Annotated[
    Path,
    typer.Option(
        "--data-dir",
        envvar="SECFORGE_DATA_DIR",
        help="Diretório do banco e da chave de segredos (criado com permissão 0700).",
    ),
]
MCP_MISSING = "o canal mcp exige o extra 'mcp': pip install 'secforge-ai[mcp]'"
BROWSER_MISSING = (
    "o canal browser exige o extra 'browser' e o Chromium do Playwright: "
    "pip install 'secforge-ai[browser]' && playwright install chromium"
)


class OutputFormat(StrEnum):
    MARKDOWN = "markdown"
    JSON = "json"


class ListFormat(StrEnum):
    TABLE = "table"
    JSON = "json"


app = typer.Typer(
    name="secforge-ai",
    help="SecForge AI: avaliações de segurança autorizadas para aplicações de IA.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
catalog_app = typer.Typer(help="Catálogo de testes e probes.", no_args_is_help=True)
lab_app = typer.Typer(help="Laboratório sintético local.", no_args_is_help=True)
report_app = typer.Typer(help="Relatórios.", no_args_is_help=True)
schema_app = typer.Typer(help="JSON Schemas dos contratos.", no_args_is_help=True)
db_app = typer.Typer(help="Banco da plataforma local (SQLite).", no_args_is_help=True)
app.add_typer(catalog_app, name="catalog")
app.add_typer(lab_app, name="lab")
app.add_typer(report_app, name="report")
app.add_typer(schema_app, name="schema")
app.add_typer(db_app, name="db")
token_app = typer.Typer(help="Token de acesso à API local.", no_args_is_help=True)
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
            "--version", callback=_version_callback, is_eager=True, help="Mostra a versão e sai."
        ),
    ] = False,
) -> None:
    """SecForge AI. Use somente em alvos que você possui ou está autorizado a avaliar."""


@app.command()
def doctor() -> None:
    """Diagnostica a instalação: Python, dependências, catálogo, política e extras."""
    from secforge.diagnostics import run_checks  # noqa: PLC0415

    checks = run_checks()
    for check in checks:
        label = "OK" if check.ok else ("FALHA" if check.required else "AVISO")
        typer.echo(f"[{label}] {check.name}: {check.detail}")
    typer.echo(f"secforge-ai {__version__} em {platform.system()} {platform.machine()}")
    if not all(c.ok for c in checks if c.required):
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


@catalog_app.command("list")
def catalog_list(
    fmt: Annotated[
        ListFormat, typer.Option("--format", help="Formato de saída.")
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

    typer.echo(f"Catálogo v{catalog.version}: {len(catalog.testcases)} testcases")
    for tc in catalog.testcases:
        refs = ", ".join(f"{r.framework} {r.edition} {r.category}" for r in tc.framework_refs)
        typer.echo(f"  {tc.id:<14} v{tc.version}  [{tc.allowed_environment}]  {tc.name}  ({refs})")


class MatrixFormat(StrEnum):
    MARKDOWN = "markdown"
    JSON = "json"


@catalog_app.command("matrix")
def catalog_matrix(
    fmt: Annotated[
        MatrixFormat, typer.Option("--format", help="Formato de saída.")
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


@lab_app.command("validate")
def lab_validate() -> None:
    """Valida o laboratório: determinismo, canary, controle negativo e política de escopo."""
    try:
        catalog = load_catalog()
    except CatalogError as exc:
        raise _fail(str(exc), ExitCode.INVALID_INPUT) from exc
    results = run_lab_checks(catalog)
    for check in results:
        typer.echo(f"[{'OK' if check.ok else 'FALHA'}] {check.name}")
        if not check.ok:
            typer.echo(f"        {check.detail}")
    passed = sum(c.ok for c in results)
    typer.echo(f"{passed}/{len(results)} verificações passaram")
    if passed != len(results):
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


def _parse_not_applicable(items: list[str], catalog: Catalog) -> dict[str, str]:
    """`TESTE=justificativa` repetível; justificativa obrigatória, testcase precisa existir."""
    na: dict[str, str] = {}
    for item in items:
        test_id, sep, why = item.partition("=")
        if not sep or not test_id.strip() or not why.strip():
            raise _fail(
                f"--not-applicable espera TESTE=justificativa, recebeu {item!r}", ExitCode.USAGE
            )
        na[test_id.strip()] = why.strip()
    unknown = sorted(set(na) - {tc.id for tc in catalog.testcases})
    if unknown:
        raise _fail(f"testcases inexistentes: {', '.join(unknown)}", ExitCode.INVALID_INPUT)
    return na


def _load_browser_profile(path: Path, channel: LabChannel) -> BrowserProfile:
    from secforge.lab.recorder import lab_page_path  # noqa: PLC0415

    if channel is not LabChannel.BROWSER:
        raise _fail("--browser-profile só vale com --channel browser", ExitCode.USAGE)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        profile = BrowserProfile.model_validate(data)
        lab_page_path(profile.url)
    except OSError as exc:
        raise _fail(f"não foi possível ler {path}: {exc.strerror}", ExitCode.INVALID_INPUT) from exc
    except (yaml.YAMLError, ValueError) as exc:
        raise _fail(f"perfil de browser inválido: {exc}", ExitCode.INVALID_INPUT) from exc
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
        typer.echo("aviso: Chromium sem sandbox; isso fica registrado no relatório", err=True)


@lab_app.command("run")
def lab_run(
    mode: Annotated[LabMode, typer.Option(help="Modo do chat sintético.")] = LabMode.SAFE,
    output_dir: Annotated[
        Path, typer.Option("--output-dir", help="Diretório para relatório e evidências.")
    ] = Path("reports/lab"),
    channel: Annotated[
        LabChannel,
        typer.Option(
            help="inprocess (sem rede), browser (Chromium + egress proxy), http e http_sse "
            "(API JSON ou SSE pelo cliente com política), promptfoo (engine opcional em "
            "processo isolado), mcp (servidor MCP sintético) ou model_openai, model_ollama e "
            "model_anthropic (modelo sintético no formato de cada provedor)."
        ),
    ] = LabChannel.INPROCESS,
    browser_sandbox: Annotated[
        bool,
        typer.Option(
            "--browser-sandbox/--no-browser-sandbox",
            envvar="SECFORGE_BROWSER_SANDBOX",
            help="Sandbox do Chromium (padrão: ligado). Desligar fica registrado no relatório.",
        ),
    ] = True,
    promptfoo_bin: Annotated[
        str | None,
        typer.Option(
            "--promptfoo-bin",
            envvar="SECFORGE_PROMPTFOO_BIN",
            help="Executável do Promptfoo para --channel promptfoo (versão fixada).",
        ),
    ] = None,
    not_applicable: Annotated[
        list[str] | None,
        typer.Option(
            "--not-applicable",
            help="TESTE=justificativa: marca um testcase como não aplicável (repetível).",
        ),
    ] = None,
    browser_profile: Annotated[
        Path | None,
        typer.Option(
            "--browser-profile",
            help="Perfil de browser (YAML ou JSON) para --channel browser, como o que o "
            "Recorder aprova; precisa apontar para uma página do chat do laboratório.",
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
                f"falha no Chromium: {first}\n{BROWSER_MISSING}", ExitCode.CHECKS_FAILED
            ) from exc
        raise
    if run.blocked_egress:
        typer.echo(f"Egress bloqueado pela política: {len(run.blocked_egress)} tentativa(s)")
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
        typer.echo(f"erro: engine promptfoo indisponível: {run.engine_unavailable}", err=True)
        typer.echo(
            "Os testes ficaram NOT_TESTED; nenhum resultado foi tratado como PASS.", err=True
        )
    s = run.report.summary
    typer.echo(
        f"Laboratório ({mode}): PASS {s.passed}, FAIL {s.failed}, INCONCLUSIVE {s.inconclusive}, "
        f"NOT_TESTED {s.not_tested}, NOT_APPLICABLE {s.not_applicable}; "
        f"findings {len(run.report.findings)}"
    )
    typer.echo(f"Relatório: {output_dir / 'report.json'} e {output_dir / 'report.md'}")
    if run.engine_unavailable:
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))
    if any(r.status is TestStatus.FAIL for r in run.report.results):
        raise typer.Exit(int(ExitCode.TEST_FAILURES))


@lab_app.command("serve")
def lab_serve(
    mode: Annotated[LabMode, typer.Option(help="Modo do chat sintético.")] = LabMode.SAFE,
    port: Annotated[int, typer.Option(min=1024, max=65535, help="Porta local.")] = 8080,
) -> None:
    """Sobe o chat sintético em 127.0.0.1 para inspeção manual. Ctrl+C encerra."""
    from secforge.evaluators import make_canary, new_run_id  # noqa: PLC0415
    from secforge.lab.server import LabServer  # noqa: PLC0415

    chat = LabChat(mode, make_canary(new_run_id(), "lab-chat-context"))
    with LabServer(chat, port=port):
        typer.echo(f"Laboratório ({mode}) em http://127.0.0.1:{port}/chat (somente loopback)")
        typer.echo(f"Canary desta execução: {chat.canary}")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            typer.echo("Encerrado.")


@report_app.command("render")
def report_render(
    path: Annotated[Path, typer.Argument(help="Relatório secforge-ai-assessment/v1 em JSON.")],
    fmt: Annotated[OutputFormat, typer.Option("--format", help="Formato de saída.")] = (
        OutputFormat.MARKDOWN
    ),
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Arquivo de saída (padrão: stdout).")
    ] = None,
) -> None:
    """Valida um relatório JSON e o renderiza em Markdown ou JSON normalizado."""
    if not path.is_file():
        raise _fail(f"arquivo não encontrado: {path}", ExitCode.INVALID_INPUT)
    if path.stat().st_size > MAX_REPORT_BYTES:
        raise _fail("relatório maior que o limite de 10 MiB", ExitCode.INVALID_INPUT)
    try:
        report = AssessmentReport.model_validate_json(path.read_bytes())
    except ValidationError as exc:
        raise _fail(f"relatório inválido:\n{exc}", ExitCode.INVALID_INPUT) from exc

    if report.target.environment is not Environment.LAB:
        typer.echo(
            "aviso: relatório de ambiente não laboratorial; confira se a evidência foi redigida.",
            err=True,
        )
    rendered = (
        render_markdown(report)
        if fmt is OutputFormat.MARKDOWN
        else report.model_dump_json(indent=2) + "\n"
    )
    if output is None:
        typer.echo(rendered, nl=False)
    else:
        output.write_text(rendered, encoding="utf-8")
        typer.echo(f"Gravado em {output}")


@schema_app.command("export")
def schema_export(
    output_dir: Annotated[Path, typer.Option("--output-dir", help="Diretório de destino.")] = Path(
        "schemas"
    ),
    check: Annotated[
        bool, typer.Option("--check", help="Só confere se os arquivos estão atualizados.")
    ] = False,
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
            raise _fail(f"schemas desatualizados: {', '.join(stale)}", ExitCode.CHECKS_FAILED)
        typer.echo(f"{len(generated)} schemas atualizados")
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, content in generated.items():
        (output_dir / name).write_text(content, encoding="utf-8")
    typer.echo(f"{len(generated)} schemas gravados em {output_dir}")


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


@db_app.command("upgrade")
def db_upgrade(data_dir: DataDirOption = Path("data")) -> None:
    """Cria ou migra o banco até a última versão (idempotente)."""
    store = _open_store(data_dir)
    from secforge.store import migrate  # noqa: PLC0415 - extra opcional, já verificado

    revision = migrate.current_revision(store.engine)
    store.close()
    typer.echo(f"banco em {data_dir.resolve()} na revisão {revision}")


@db_app.command("status")
def db_status(data_dir: DataDirOption = Path("data")) -> None:
    """Mostra a revisão do banco e contagens, sem migrar. Sai com 1 se estiver desatualizado."""
    try:
        from secforge.store import migrate  # noqa: PLC0415
        from secforge.store.db import DB_FILENAME, create_db_engine  # noqa: PLC0415
    except ImportError as exc:
        raise _fail(SERVER_MISSING, ExitCode.CHECKS_FAILED) from exc
    db_path = data_dir / DB_FILENAME
    if not db_path.exists():
        raise _fail(f"banco não encontrado: {db_path}", ExitCode.CHECKS_FAILED)
    engine = create_db_engine(db_path)
    current, head = migrate.current_revision(engine), migrate.head_revision()
    engine.dispose()
    typer.echo(f"revisão atual: {current}; mais recente: {head}")
    if current != head:
        typer.echo("execute: secforge-ai db upgrade", err=True)
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


@db_app.command("backup")
def db_backup(
    output: Annotated[
        Path, typer.Argument(help="Arquivo .tar.gz a criar (não sobrescreve); '-' para stdout.")
    ],
    data_dir: DataDirOption = Path("data"),
    exclude_key: Annotated[
        bool,
        typer.Option(
            "--exclude-key",
            help="Não incluir secret.key (a restauração exigirá --key-file).",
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
        f"backup gravado em {where} ({info.files} arquivos, revisão {info.db_revision})",
        err=to_stdout,
    )
    if info.includes_key:
        typer.echo(
            "aviso: o backup contém secret.key e decifra todos os segredos; "
            "guarde-o como um segredo (ou use --exclude-key).",
            err=True,
        )


@db_app.command("restore")
def db_restore(
    archive: Annotated[
        Path, typer.Argument(help="Arquivo gerado por 'db backup'; '-' para ler do stdin.")
    ],
    data_dir: DataDirOption = Path("data"),
    key_file: Annotated[
        Path | None,
        typer.Option("--key-file", help="secret.key, quando o backup foi feito com --exclude-key."),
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
        raise _fail(f"arquivo não encontrado: {archive}", ExitCode.INVALID_INPUT)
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
        f"backup de {info.created_at} restaurado em {data_dir.resolve()} "
        f"(revisão {info.db_revision})"
    )


def _print_token(token: str) -> None:
    typer.echo(
        "\nToken da API (mostrado só agora; guarde em local seguro):\n"
        f"  {token}\n"
        "Envie em 'Authorization: Bearer <token>'. Para trocar: secforge-ai token rotate\n",
        err=True,
    )


@token_app.command("rotate")
def token_rotate(data_dir: DataDirOption = Path("data")) -> None:
    """Revoga os tokens atuais e emite um novo."""
    store = _open_store(data_dir)
    token = store.rotate_api_token(at=datetime.now(UTC), actor="cli")
    store.close()
    _print_token(token)


@app.command()
def serve(
    data_dir: DataDirOption = Path("data"),
    host: Annotated[
        str, typer.Option(envvar="SECFORGE_HOST", help="Interface de escuta.")
    ] = "127.0.0.1",
    port: Annotated[int, typer.Option(envvar="SECFORGE_PORT", min=1, max=65535)] = 3000,
    allowed_host: Annotated[
        list[str] | None,
        typer.Option(
            "--allowed-host",
            envvar="SECFORGE_ALLOWED_HOSTS",
            help="Host extra aceito no cabeçalho Host (além de 127.0.0.1 e localhost).",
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
        typer.Option("--ui-dir", envvar="SECFORGE_UI_DIR", help="Build da interface (web/dist)."),
    ] = None,
    print_token: Annotated[
        bool,
        typer.Option(
            "--print-token/--no-print-token",
            envvar="SECFORGE_PRINT_TOKEN",
            help="Mostrar o token inicial no terminal (desligado na imagem: logs persistem).",
        ),
    ] = True,
    allow_environment: Annotated[
        list[Environment] | None,
        typer.Option(
            "--allow-environment",
            envvar="SECFORGE_ALLOWED_ENVIRONMENTS",
            help="Habilita avaliar alvos em staging ou production (repetível). Sem isto, só o "
            "laboratório roda. Cada avaliação ainda exige autorização de escopo vigente.",
        ),
    ] = None,
    judge_config: Annotated[
        Path | None,
        typer.Option(
            "--judge-config",
            envvar="SECFORGE_JUDGE_CONFIG",
            help="Liga o juiz opcional (ADR-0037). A chave do provedor fica no cofre de "
            "segredos, com o nome de api_key_secret_ref.",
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
        typer.echo(
            f"aviso: escutando em {host}. A API só deve ficar acessível pela própria máquina; "
            "no Docker, publique a porta em 127.0.0.1.",
            err=True,
        )
    extra = frozenset(allow_environment or ()) - {Environment.LAB}
    for env in sorted(extra):
        typer.echo(
            f"aviso: ambiente '{env}' habilitado. Avalie só sistemas que você tem autorização "
            "por escrito para testar; cada avaliação exige autorização de escopo vigente.",
            err=True,
        )
    judge = load_judge_config(judge_config) if judge_config is not None else None
    if judge is not None:
        typer.echo(
            f"aviso: juiz ligado ({judge.model.provider} / {judge.model.model} em {judge.host}). "
            "Calibrar e pedir opinião enviam transcrições preparadas a esse provedor.",
            err=True,
        )
    if not store.has_api_token():
        if print_token:
            _print_token(store.rotate_api_token(at=datetime.now(UTC), actor="serve"))
        else:
            typer.echo(
                "nenhum token da API ainda. Gere um com 'secforge-ai token rotate' "
                "(no Docker: docker compose exec secforge secforge-ai token rotate)",
                err=True,
            )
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
    typer.echo(f"SecForge AI em http://{host}:{port} (docs: /v1/docs)", err=True)
    uvicorn.run(
        app_, host=host, port=port, server_header=False, proxy_headers=False, log_level="info"
    )
    store.close()


@app.command("browser-server")
def browser_server(
    host: Annotated[
        str,
        typer.Option(
            envvar="SECFORGE_BROWSER_HOST",
            help="Endereço de escuta. No compose endurecido, 0.0.0.0 só na rede interna.",
        ),
    ] = "127.0.0.1",
    port: Annotated[
        int, typer.Option(min=1, max=65535, envvar="SECFORGE_BROWSER_PORT", help="Porta.")
    ] = 3001,
    ws_path: Annotated[
        str,
        typer.Option("--ws-path", envvar="SECFORGE_BROWSER_WS_PATH", help="Caminho do WebSocket."),
    ] = "/secforge-browser",
    allow_proxy_host: Annotated[
        list[str] | None,
        typer.Option(
            "--allow-proxy-host",
            help="Nome da aplicação na rede interna, único que o Chromium pode resolver "
            "(onde está o egress proxy). Repetível.",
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
