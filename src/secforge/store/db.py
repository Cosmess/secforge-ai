"""Conexão com o SQLite da instalação local (ADR-0004, ADR-0020).

Cada conexão nasce com WAL, chaves estrangeiras e `busy_timeout`. Datas são gravadas como
texto ISO 8601 em UTC e voltam com fuso horário: o domínio rejeita datas ingênuas.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, String, TypeDecorator, create_engine, event
from sqlalchemy.engine.interfaces import Dialect
from sqlalchemy.pool import ConnectionPoolEntry

DB_FILENAME = "secforge.db"
BUSY_TIMEOUT_MS = 5000


class UTCDateTime(TypeDecorator[datetime]):
    """Datetime com fuso horário obrigatório, gravado como ISO 8601 em UTC.

    Texto em UTC com largura fixa preserva a ordenação lexicográfica igual à temporal.
    """

    impl = String(32)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("datas gravadas no banco precisam ter fuso horário")
        return value.astimezone(UTC).isoformat(timespec="microseconds")

    def process_result_value(self, value: str | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return datetime.fromisoformat(value).astimezone(UTC)


def _on_connect(dbapi_connection: Any, _record: ConnectionPoolEntry) -> None:
    if not isinstance(dbapi_connection, sqlite3.Connection):  # pragma: no cover - só SQLite
        return
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()


def prepare_data_dir(data_dir: Path) -> Path:
    """Cria o diretório de dados (0700) e o banco (0600) e devolve o caminho do banco."""
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(data_dir, 0o700)
    db_path = data_dir / DB_FILENAME
    if not db_path.exists():
        # Criado vazio com 0600 antes da primeira conexão: o SQLite cria -wal e -shm com o
        # mesmo modo do arquivo principal.
        os.close(os.open(db_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    for path in (db_path, *(data_dir / f"{DB_FILENAME}{s}" for s in ("-wal", "-shm"))):
        if path.exists():
            path.chmod(0o600)
    return db_path


def create_db_engine(db_path: Path) -> Engine:
    """Engine SQLAlchemy para o arquivo `db_path`, com os pragmas aplicados a cada conexão."""
    engine = create_engine(f"sqlite:///{db_path}")
    event.listen(engine, "connect", _on_connect)
    return engine
