"""Peças compartilhadas pelos comandos da CLI."""

from __future__ import annotations

from enum import IntEnum

import typer

from secforge.i18n import tr


class ExitCode(IntEnum):
    OK = 0
    CHECKS_FAILED = 1
    USAGE = 2
    INVALID_INPUT = 3
    TEST_FAILURES = 4


def fail(message: str, code: ExitCode) -> typer.Exit:
    typer.echo(tr("cli.error", message=message), err=True)
    return typer.Exit(int(code))
