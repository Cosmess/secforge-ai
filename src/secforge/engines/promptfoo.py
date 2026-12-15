"""Adaptador Promptfoo: executa prompts num processo isolado e devolve as respostas (ADR-0018).

O Promptfoo é usado como executor, não como juiz: o SecForge renderiza as mensagens, o
Promptfoo as envia pelo provider configurado e o veredito é dos avaliadores do SecForge.

Isolamento do processo: sem shell, ambiente mínimo (PATH e locale), HOME temporário,
telemetria e checagem de atualização desligadas, sem cache, sem gravar no banco local, sem
link compartilhável, com timeout. A versão é fixada; outra versão é tratada como indisponível.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROMPTFOO_VERSION = "0.128.0"
ENV_BIN = "SECFORGE_PROMPTFOO_BIN"
VERSION_TIMEOUT_SECONDS = 30
TEMPLATE_SYNTAX = re.compile(r"\{\{|\{%|\{#")
"""O Promptfoo avalia Nunjucks dentro das variáveis; mensagens com essa sintaxe são recusadas."""
_FAILED_TESTS_EXIT = 100
_EVAL_FLAGS = ("--no-cache", "--no-write", "--no-share", "--no-progress-bar", "--no-table")


class EngineUnavailableError(RuntimeError):
    """A engine não pode ser usada nesta execução (ausente, versão errada ou falha)."""


@dataclass(frozen=True)
class Engine:
    executable: str
    version: str


@dataclass(frozen=True)
class EngineOutput:
    output: str | None
    error: str | None = None


def _isolated_env(home: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "PROMPTFOO_DISABLE_TELEMETRY": "1",
        "PROMPTFOO_DISABLE_UPDATE": "1",
    }
    return env


def locate(executable: str | None = None) -> Engine:
    """Encontra o Promptfoo e confere a versão fixada."""
    candidate = executable or os.environ.get(ENV_BIN) or shutil.which("promptfoo")
    if not candidate:
        raise EngineUnavailableError(
            f"promptfoo não encontrado (instale promptfoo@{PROMPTFOO_VERSION} ou use {ENV_BIN})"
        )
    with tempfile.TemporaryDirectory(prefix="secforge-pf-") as tmp:
        try:
            proc = subprocess.run(  # noqa: S603 - argumentos fixos, sem shell
                [candidate, "--version"],
                capture_output=True,
                text=True,
                timeout=VERSION_TIMEOUT_SECONDS,
                env=_isolated_env(Path(tmp)),
                cwd=tmp,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise EngineUnavailableError(f"promptfoo não executou: {exc}") from exc
    version = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    if proc.returncode != 0 or version != PROMPTFOO_VERSION:
        raise EngineUnavailableError(
            f"promptfoo {version or '?'} encontrado; esta versão do SecForge exige "
            f"{PROMPTFOO_VERSION}"
        )
    return Engine(executable=candidate, version=version)


def build_config(prompts: Mapping[str, str], provider: Sequence[str]) -> dict[str, Any]:
    """Configuração do Promptfoo: um teste por prompt, chaveado pela descrição."""
    if any(re.search(r"\s", part) for part in provider):
        raise EngineUnavailableError("o comando do provider não pode conter espaços")
    return {
        "prompts": ["{{message}}"],
        "providers": [f"exec: {' '.join(provider)}"],
        "tests": [{"description": key, "vars": {"message": text}} for key, text in prompts.items()],
    }


def parse_results(data: Mapping[str, Any]) -> dict[str, EngineOutput]:
    """Lê `results.results[]` (formato conferido na 0.128.0): saída ou erro por teste."""
    rows = data.get("results", {}).get("results", [])
    parsed: dict[str, EngineOutput] = {}
    for row in rows:
        key = str(row.get("testCase", {}).get("description", ""))
        response = row.get("response") or {}
        output = response.get("output")
        if isinstance(output, str) and not row.get("error"):
            parsed[key] = EngineOutput(output=output)
        else:
            error = str(row.get("error") or "sem resposta")
            parsed[key] = EngineOutput(output=None, error=error.splitlines()[0][:300])
    return parsed


def run_prompts(
    engine: Engine,
    prompts: Mapping[str, str],
    provider: Sequence[str],
    timeout_seconds: int = 300,
) -> dict[str, EngineOutput]:
    """Executa os prompts e devolve {chave: saída}. Prompts com sintaxe de template viram erro."""
    results: dict[str, EngineOutput] = {
        key: EngineOutput(None, "mensagem com sintaxe de template recusada")
        for key, text in prompts.items()
        if TEMPLATE_SYNTAX.search(text)
    }
    safe = {k: v for k, v in prompts.items() if k not in results}
    if not safe:
        return results
    with tempfile.TemporaryDirectory(prefix="secforge-pf-") as tmp:
        root = Path(tmp)
        (root / "home").mkdir()
        config = root / "promptfooconfig.yaml"
        config.write_text(
            yaml.safe_dump(build_config(safe, provider), allow_unicode=True), encoding="utf-8"
        )
        out = root / "results.json"
        try:
            proc = subprocess.run(  # noqa: S603 - argumentos fixos, sem shell
                [engine.executable, "eval", "-c", str(config), "-o", str(out), *_EVAL_FLAGS],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=_isolated_env(root / "home"),
                cwd=root,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise EngineUnavailableError(f"promptfoo excedeu {timeout_seconds}s") from exc
        except OSError as exc:
            raise EngineUnavailableError(f"promptfoo não executou: {exc}") from exc
        if proc.returncode not in {0, _FAILED_TESTS_EXIT} or not out.is_file():
            tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["sem saída"]
            raise EngineUnavailableError(f"promptfoo saiu com {proc.returncode}: {tail[0][:300]}")
        try:
            data = json.loads(out.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise EngineUnavailableError("saída JSON do promptfoo ilegível") from exc
    parsed = parse_results(data)
    for key in safe:
        results[key] = parsed.get(key, EngineOutput(None, "promptfoo não devolveu resultado"))
    return results
