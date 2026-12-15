"""Migrações e configuração do SQLite (ADR-0004, ADR-0020)."""

from __future__ import annotations

import stat
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text

from secforge.store import Store, migrate
from secforge.store.db import create_db_engine, prepare_data_dir
from secforge.store.models import Base


def test_migrated_schema_matches_models(tmp_path: Path) -> None:
    """Mudou um modelo sem migração? Este teste falha com a diferença."""
    engine = create_db_engine(prepare_data_dir(tmp_path))
    migrate.upgrade(engine)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
    assert migrate.current_revision(engine) == migrate.head_revision()


def test_downgrade_and_upgrade_round_trip(tmp_path: Path) -> None:
    engine = create_db_engine(prepare_data_dir(tmp_path))
    migrate.upgrade(engine)
    migrate.downgrade(engine, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    migrate.upgrade(engine)
    assert "assessments" in inspect(engine).get_table_names()


def test_open_is_idempotent(tmp_path: Path) -> None:
    Store.open(tmp_path).close()
    store = Store.open(tmp_path)
    assert migrate.current_revision(store.engine) == migrate.head_revision()
    store.close()


def test_pragmas_on_every_connection(store: Store) -> None:
    with store.engine.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == 5000


def test_data_dir_is_private(tmp_path: Path) -> None:
    data = tmp_path / "data"
    store = Store.open(data)  # aberto: -wal e -shm existem
    assert stat.S_IMODE(data.stat().st_mode) == 0o700
    for name in ("secret.key", "secforge.db", "secforge.db-wal", "secforge.db-shm"):
        assert stat.S_IMODE((data / name).stat().st_mode) == 0o600, name
    store.close()
