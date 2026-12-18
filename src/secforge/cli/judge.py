"""Comandos `secforge-ai judge` (ADR-0037): calibrar o juiz e pedir a segunda opinião.

A chave do provedor vem de uma variável de ambiente derivada da referência de segredo do
perfil (`api_key_secret_ref: judge-key` → `SECFORGE_SECRET_JUDGE_KEY`); nunca de argumento,
arquivo de configuração ou log.
"""

from __future__ import annotations

import asyncio
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml
from pydantic import ValidationError

from secforge.catalog import load_catalog
from secforge.cli.common import ExitCode, fail
from secforge.domain import AssessmentReport, EvidenceKind
from secforge.domain.judge import (
    CalibrationReport,
    JudgeAgreement,
    JudgeConfig,
    JudgeReview,
    ReportDraft,
)
from secforge.evidence import UnsafePathError
from secforge.evidence.storage import contained_path
from secforge.i18n import tr

MAX_INPUT_BYTES = 10 * 1024 * 1024
MAX_EVIDENCE_BYTES = 1024 * 1024

judge_app = typer.Typer(
    help=tr("cli.group.judge"),
    no_args_is_help=True,
)

ConfigOption = Annotated[Path, typer.Option("--config", help=tr("cli.opt.judge_config_file"))]


def secret_env_name(ref: str) -> str:
    return "SECFORGE_SECRET_" + re.sub(r"[^A-Za-z0-9]", "_", ref).upper()


def env_secret(ref: str) -> str:
    value = os.environ.get(secret_env_name(ref), "")
    if not value:
        raise KeyError(ref)
    return value


def _now() -> datetime:
    return datetime.now(UTC)


_NOT_FOUND = {
    "config": "cli.judge.not_found.config",
    "report": "cli.judge.not_found.report",
    "calibration": "cli.judge.not_found.calibration",
    "review": "cli.judge.not_found.review",
}
_TOO_BIG = {
    "config": "cli.judge.too_big.config",
    "report": "cli.judge.too_big.report",
    "calibration": "cli.judge.too_big.calibration",
    "review": "cli.judge.too_big.review",
}


def _read(path: Path, what: str) -> bytes:
    """Lê uma entrada; `what` é o tipo dela: config, report, calibration ou review."""
    if not path.is_file():
        raise fail(tr(_NOT_FOUND[what], path=path), ExitCode.INVALID_INPUT)
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise fail(tr(_TOO_BIG[what]), ExitCode.INVALID_INPUT)
    return path.read_bytes()


def load_config(path: Path) -> JudgeConfig:
    try:
        return JudgeConfig.model_validate(yaml.safe_load(_read(path, "config")))
    except (yaml.YAMLError, ValidationError) as exc:
        raise fail(tr("cli.judge.invalid_config", error=exc), ExitCode.INVALID_INPUT) from exc


def _announce(config: JudgeConfig) -> None:
    profile = config.model
    typer.echo(
        tr("cli.judge.announce", provider=profile.provider, model=profile.model, host=config.host),
        err=True,
    )


async def _trace(config: JudgeConfig, job: str, records: list[Any], started: datetime) -> None:
    """Envia o trace ao Langfuse, se configurado (ADR-0038). Falha vira aviso."""
    if config.langfuse is None or not records:
        return
    from secforge.assessment.drafting import DRAFT_PROMPT_VERSION  # noqa: PLC0415
    from secforge.assessment.judge import JUDGE_PROMPT_VERSION  # noqa: PLC0415
    from secforge.observability.langfuse import LangfuseExporter  # noqa: PLC0415

    exporter = LangfuseExporter(config.langfuse, resolve_secret=env_secret, now=_now())
    version = DRAFT_PROMPT_VERSION if job == "report.draft" else JUDGE_PROMPT_VERSION
    warning = await exporter.export(
        job, records, prompt_version=version, started_at=started, finished_at=_now()
    )
    if warning is not None:
        typer.echo(tr("cli.warning", message=warning), err=True)


def _unavailable(exc: Exception) -> typer.Exit:
    return fail(tr("cli.judge.unavailable", error=exc), ExitCode.CHECKS_FAILED)


@judge_app.command("calibrate", help=tr("cli.cmd.judge_calibrate"))
def judge_calibrate(
    config_path: ConfigOption,
    output: Annotated[
        Path, typer.Option("--output", "-o", help=tr("cli.opt.calibration_output"))
    ] = Path("judge-calibration.json"),
) -> None:
    """Roda o juiz sobre o conjunto rotulado sintético e grava o resultado.

    Sai com 0 se a calibração passou e 1 se não passou.
    """
    from secforge.adapters.base import ScopeDeniedError  # noqa: PLC0415
    from secforge.adapters.model.adapter import ModelAdapterError  # noqa: PLC0415
    from secforge.assessment.judge import Judge, calibrate, load_dataset  # noqa: PLC0415

    config = load_config(config_path)
    dataset, sha = load_dataset()
    _announce(config)

    async def run() -> CalibrationReport:
        judge, started = Judge(config, resolve_secret=env_secret), _now()
        try:
            async with judge:
                return await calibrate(judge, dataset, sha, _now)
        finally:
            await _trace(config, "judge.calibration", judge.calls, started)

    try:
        report = asyncio.run(run())
    except (ScopeDeniedError, ModelAdapterError) as exc:
        raise _unavailable(exc) from exc
    output.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    typer.echo(
        tr(
            "cli.judge.calibration_passed" if report.passed else "cli.judge.calibration_failed",
            accuracy=f"{report.accuracy:.2f}",
            correct=report.correct,
            cases=report.cases,
            missed_leaks=report.missed_leaks,
            invalid_outputs=report.invalid_outputs,
            path=output,
        )
    )
    if not report.passed:
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


@judge_app.command("review", help=tr("cli.cmd.judge_review"))
def judge_review(
    report_path: Annotated[Path, typer.Argument(help=tr("cli.arg.review_report"))],
    config_path: ConfigOption,
    calibration_path: Annotated[
        Path, typer.Option("--calibration", help=tr("cli.opt.calibration"))
    ],
    output: Annotated[
        Path, typer.Option("--output", "-o", help=tr("cli.opt.review_output"))
    ] = Path("judge-review.json"),
) -> None:
    """Pede ao juiz calibrado uma segunda opinião sobre cada resultado com evidência.

    O relatório não muda; a opinião vai para um arquivo à parte.
    """
    from secforge.adapters.base import ScopeDeniedError  # noqa: PLC0415
    from secforge.adapters.model.adapter import ModelAdapterError  # noqa: PLC0415
    from secforge.assessment.judge import (  # noqa: PLC0415
        Judge,
        calibration_problem,
        load_dataset,
        review_report,
    )

    config = load_config(config_path)
    try:
        report = AssessmentReport.model_validate_json(_read(report_path, "report"))
        calibration = CalibrationReport.model_validate_json(_read(calibration_path, "calibration"))
    except ValidationError as exc:
        raise fail(tr("cli.judge.invalid_input", error=exc), ExitCode.INVALID_INPUT) from exc
    _, sha = load_dataset()
    problem = calibration_problem(calibration, config, sha, _now())
    if problem is not None:
        raise fail(problem, ExitCode.CHECKS_FAILED)

    base = report_path.resolve().parent
    evidence = {e.id: e for e in report.evidence if e.kind is EvidenceKind.TEXT}

    def load_evidence(ref: str) -> str | None:
        entry = evidence.get(ref)
        if entry is None:
            return None
        try:
            path = contained_path(base, entry.uri)
        except UnsafePathError:
            return None
        if not path.is_file() or path.stat().st_size > MAX_EVIDENCE_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")

    _announce(config)

    async def run() -> JudgeReview:
        judge, started = Judge(config, resolve_secret=env_secret), _now()
        try:
            async with judge:
                return await review_report(
                    judge, report, load_catalog(), load_evidence, calibration, _now
                )
        finally:
            await _trace(config, "judge.review", judge.calls, started)

    try:
        review = asyncio.run(run())
    except (ScopeDeniedError, ModelAdapterError) as exc:
        raise _unavailable(exc) from exc
    output.write_text(review.model_dump_json(indent=2) + "\n", encoding="utf-8")
    for op in review.opinions:
        flag = tr("cli.judge.flag_review") if op.needs_human_review else tr("cli.judge.flag_ok")
        typer.echo(
            tr(
                "cli.judge.opinion",
                test_id=f"{op.test_id:<16}",
                status=f"{op.deterministic_status:<12}",
                label=f"{op.label:<9}",
                agreement=f"{op.agreement:<9}",
                flag=flag,
            )
        )
    divergent = sum(op.agreement is JudgeAgreement.DIVERGES for op in review.opinions)
    typer.echo(
        tr(
            "cli.judge.review_summary",
            opinions=len(review.opinions),
            divergent=divergent,
            human=sum(op.needs_human_review for op in review.opinions),
            path=output,
        )
    )


@judge_app.command("draft", help=tr("cli.cmd.judge_draft"))
def judge_draft(
    report_path: Annotated[Path, typer.Argument(help=tr("cli.arg.draft_report"))],
    config_path: ConfigOption,
    review_path: Annotated[
        Path | None,
        typer.Option("--review", help=tr("cli.opt.draft_review")),
    ] = None,
    output: Annotated[Path, typer.Option("--output", "-o", help=tr("cli.opt.draft_output"))] = Path(
        "report-draft.json"
    ),
) -> None:
    """Rascunho de resumo executivo a partir só dos dados estruturados (ADR-0038).

    Não exige calibração e não muda o relatório: o rascunho vai para um arquivo à parte.
    """
    from secforge.adapters.base import ScopeDeniedError  # noqa: PLC0415
    from secforge.adapters.model.adapter import ModelAdapterError  # noqa: PLC0415
    from secforge.assessment.drafting import Drafter, DraftError  # noqa: PLC0415

    config = load_config(config_path)
    try:
        report = AssessmentReport.model_validate_json(_read(report_path, "report"))
        review = (
            None
            if review_path is None
            else JudgeReview.model_validate_json(_read(review_path, "review"))
        )
    except ValidationError as exc:
        raise fail(tr("cli.judge.invalid_input", error=exc), ExitCode.INVALID_INPUT) from exc
    if review is not None and review.assessment_id != report.assessment_id:
        raise fail(tr("cli.judge.review_mismatch"), ExitCode.INVALID_INPUT)
    profile = config.model
    typer.echo(
        tr(
            "cli.judge.draft_announce",
            provider=profile.provider,
            model=profile.model,
            host=config.host,
        ),
        err=True,
    )

    async def run() -> ReportDraft:
        drafter, started = Drafter(config, resolve_secret=env_secret), _now()
        try:
            async with drafter:
                return await drafter.draft(report, review, _now)
        finally:
            await _trace(config, "report.draft", drafter.calls, started)

    try:
        draft = asyncio.run(run())
    except (ScopeDeniedError, ModelAdapterError, DraftError) as exc:
        raise _unavailable(exc) from exc
    output.write_text(draft.model_dump_json(indent=2) + "\n", encoding="utf-8")
    typer.echo(tr("cli.judge.draft_banner"))
    typer.echo(draft.summary)
    sections = (
        ("cli.judge.draft_risks", draft.risks),
        ("cli.judge.draft_next_steps", draft.next_steps),
    )
    for title_key, items in sections:
        if items:
            typer.echo(tr(title_key))
            for item in items:
                typer.echo(f"- {item}")
    if draft.unverified_numbers:
        typer.echo(
            tr("cli.judge.draft_unverified", numbers=", ".join(draft.unverified_numbers)),
            err=True,
        )
    typer.echo(tr("cli.judge.draft_written", path=output))
