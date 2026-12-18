"""Peças compartilhadas pelos comandos da CLI."""

from __future__ import annotations

from enum import IntEnum

import typer


class ExitCode(IntEnum):
    OK = 0
    CHECKS_FAILED = 1
    USAGE = 2
    INVALID_INPUT = 3
    TEST_FAILURES = 4


def fail(message: str, code: ExitCode) -> typer.Exit:
    typer.echo(f"erro: {message}", err=True)
    return typer.Exit(int(code))
