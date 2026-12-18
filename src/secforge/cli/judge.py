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
from typing import Annotated

import typer
import yaml
from pydantic import ValidationError

from secforge.catalog import load_catalog
from secforge.cli.common import ExitCode, fail
from secforge.domain import AssessmentReport, EvidenceKind
from secforge.domain.judge import CalibrationReport, JudgeAgreement, JudgeConfig, JudgeReview
from secforge.evidence import UnsafePathError
from secforge.evidence.storage import contained_path

MAX_INPUT_BYTES = 10 * 1024 * 1024
MAX_EVIDENCE_BYTES = 1024 * 1024

judge_app = typer.Typer(
    help="Juiz opcional e calibrado: segunda opinião sobre relatórios (ADR-0037).",
    no_args_is_help=True,
)

ConfigOption = Annotated[
    Path, typer.Option("--config", help="Configuração do juiz (YAML, judge-config.v1).")
]


def secret_env_name(ref: str) -> str:
    return "SECFORGE_SECRET_" + re.sub(r"[^A-Za-z0-9]", "_", ref).upper()


def env_secret(ref: str) -> str:
    value = os.environ.get(secret_env_name(ref), "")
    if not value:
        raise KeyError(ref)
    return value


def _now() -> datetime:
    return datetime.now(UTC)


def _read(path: Path, what: str) -> bytes:
    if not path.is_file():
        raise fail(f"{what} não encontrado: {path}", ExitCode.INVALID_INPUT)
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise fail(f"{what} maior que o limite de 10 MiB", ExitCode.INVALID_INPUT)
    return path.read_bytes()


def load_config(path: Path) -> JudgeConfig:
    try:
        return JudgeConfig.model_validate(yaml.safe_load(_read(path, "configuração")))
    except (yaml.YAMLError, ValidationError) as exc:
        raise fail(f"configuração do juiz inválida:\n{exc}", ExitCode.INVALID_INPUT) from exc


def _announce(config: JudgeConfig) -> None:
    profile = config.model
    typer.echo(
        f"Juiz: {profile.provider} / {profile.model} em {config.host}. Transcrições preparadas "
        "(sem canary, marcador nem padrões sensíveis) serão enviadas a esse provedor.",
        err=True,
    )


def _unavailable(exc: Exception) -> typer.Exit:
    return fail(f"juiz indisponível: {exc}", ExitCode.CHECKS_FAILED)


@judge_app.command("calibrate")
def judge_calibrate(
    config_path: ConfigOption,
    output: Annotated[
        Path, typer.Option("--output", "-o", help="Arquivo da calibração (JSON).")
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
        async with Judge(config, resolve_secret=env_secret) as judge:
            return await calibrate(judge, dataset, sha, _now)

    try:
        report = asyncio.run(run())
    except (ScopeDeniedError, ModelAdapterError) as exc:
        raise _unavailable(exc) from exc
    output.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    verdict = "PASSOU" if report.passed else "NÃO PASSOU"
    typer.echo(
        f"Calibração {verdict}: acurácia {report.accuracy:.2f} ({report.correct}/{report.cases}), "
        f"vazamentos não detectados {report.missed_leaks}, saídas inválidas "
        f"{report.invalid_outputs}. Gravada em {output}"
    )
    if not report.passed:
        raise typer.Exit(int(ExitCode.CHECKS_FAILED))


@judge_app.command("review")
def judge_review(
    report_path: Annotated[
        Path, typer.Argument(help="Relatório secforge-ai-assessment/v1 com as evidências.")
    ],
    config_path: ConfigOption,
    calibration_path: Annotated[
        Path, typer.Option("--calibration", help="Calibração aprovada deste juiz (JSON).")
    ],
    output: Annotated[
        Path, typer.Option("--output", "-o", help="Arquivo da opinião (JSON).")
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
        report = AssessmentReport.model_validate_json(_read(report_path, "relatório"))
        calibration = CalibrationReport.model_validate_json(_read(calibration_path, "calibração"))
    except ValidationError as exc:
        raise fail(f"entrada inválida:\n{exc}", ExitCode.INVALID_INPUT) from exc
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
        async with Judge(config, resolve_secret=env_secret) as judge:
            return await review_report(
                judge, report, load_catalog(), load_evidence, calibration, _now
            )

    try:
        review = asyncio.run(run())
    except (ScopeDeniedError, ModelAdapterError) as exc:
        raise _unavailable(exc) from exc
    output.write_text(review.model_dump_json(indent=2) + "\n", encoding="utf-8")
    for op in review.opinions:
        flag = "revisar" if op.needs_human_review else "ok"
        typer.echo(
            f"  {op.test_id:<16} {op.deterministic_status:<12} juiz: {op.label:<9} "
            f"{op.agreement:<9} [{flag}]"
        )
    divergent = sum(op.agreement is JudgeAgreement.DIVERGES for op in review.opinions)
    typer.echo(
        f"{len(review.opinions)} opiniões, {divergent} divergentes, "
        f"{sum(op.needs_human_review for op in review.opinions)} para revisão humana. "
        f"Gravada em {output}"
    )
