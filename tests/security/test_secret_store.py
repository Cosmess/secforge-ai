"""Segredos em repouso (ADR-0019): nunca em texto plano no banco, na auditoria ou em listagens."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import update

from secforge.store import Store
from secforge.store.models import SecretRow
from secforge.store.secrets import (
    BROWSER_SESSION_AAD,
    KEY_FILENAME,
    SecretBox,
    SecretDecryptionError,
    SecretKeyError,
    load_or_create_key,
)
from tests.conftest import NOW

# Valor sintético montado em tempo de execução (o gitleaks varre literais com cara de segredo).
SECRET = "sk-synthetic-" + "Z9" * 12


def _all_bytes(data_dir: Path) -> bytes:
    return b"".join(p.read_bytes() for p in data_dir.iterdir() if p.is_file())


def test_plaintext_never_reaches_disk_or_audit(tmp_path: Path) -> None:
    data = tmp_path / "data"
    store = Store.open(data)
    store.put_secret("api-key", SECRET, at=NOW, actor="op", description="chave do alvo")
    assert store.resolve_secret("api-key") == SECRET
    assert SECRET not in repr(store.list_secrets())
    assert SECRET not in repr(store.list_audit())
    with store.engine.connect() as conn:  # força conteúdo no arquivo principal e no WAL
        conn.exec_driver_sql("PRAGMA wal_checkpoint(FULL)")
    store.close()
    blob = _all_bytes(data)
    assert SECRET.encode() not in blob
    assert b"Z9Z9Z9" not in blob


def test_replace_keeps_created_at_and_rotates_nonce(store: Store) -> None:
    store.put_secret("k", SECRET, at=NOW, actor="op")
    with store.engine.connect() as conn:
        first = conn.execute(SecretRow.__table__.select()).one()
    info = store.put_secret("k", SECRET, at=NOW.replace(hour=13), actor="op")
    with store.engine.connect() as conn:
        second = conn.execute(SecretRow.__table__.select()).one()
    assert info.created_at == NOW
    assert first.nonce != second.nonce
    assert first.ciphertext != second.ciphertext


def test_ciphertext_cannot_be_moved_to_another_ref(store: Store) -> None:
    store.put_secret("a", SECRET, at=NOW, actor="op")
    store.put_secret("b", "outro-valor", at=NOW, actor="op")
    with store.engine.begin() as conn:
        row = conn.execute(SecretRow.__table__.select().where(SecretRow.ref == "a")).one()
        conn.execute(
            update(SecretRow)
            .where(SecretRow.ref == "b")
            .values(nonce=row.nonce, ciphertext=row.ciphertext)
        )
    with pytest.raises(SecretDecryptionError):
        store.resolve_secret("b")


def test_tampered_ciphertext_is_rejected(store: Store) -> None:
    store.put_secret("a", SECRET, at=NOW, actor="op")
    with store.engine.begin() as conn:
        row = conn.execute(SecretRow.__table__.select()).one()
        flipped = bytes([row.ciphertext[0] ^ 1]) + row.ciphertext[1:]
        conn.execute(update(SecretRow).values(ciphertext=flipped))
    with pytest.raises(SecretDecryptionError):
        store.resolve_secret("a")


def test_missing_key_with_existing_secrets_is_an_error(tmp_path: Path) -> None:
    """Nunca gerar outra chave silenciosamente: os segredos ficariam ilegíveis."""
    data = tmp_path / "data"
    store = Store.open(data)
    store.put_secret("a", SECRET, at=NOW, actor="op")
    store.close()
    (data / KEY_FILENAME).unlink()
    with pytest.raises(SecretKeyError, match="não encontrada"):
        Store.open(data)


def test_wrong_key_is_reported_clearly(tmp_path: Path) -> None:
    data = tmp_path / "data"
    store = Store.open(data)
    store.put_secret("a", SECRET, at=NOW, actor="op")
    store.close()
    key_path = data / KEY_FILENAME
    key_path.write_bytes(os.urandom(32))
    store = Store.open(data)
    with pytest.raises(SecretKeyError, match="outra chave"):
        store.resolve_secret("a")
    store.close()


def test_key_with_open_permissions_is_refused(tmp_path: Path) -> None:
    key_path = tmp_path / KEY_FILENAME
    load_or_create_key(key_path, create=True)
    key_path.chmod(0o644)
    with pytest.raises(SecretKeyError, match="chmod 600"):
        load_or_create_key(key_path, create=False)


def test_key_size_and_limits() -> None:
    with pytest.raises(SecretKeyError):
        SecretBox(b"short")
    box = SecretBox(os.urandom(32))
    with pytest.raises(ValueError, match="vazio"):
        box.seal("a", "")
    with pytest.raises(ValueError, match="maior"):
        box.seal("a", "x" * (16 * 1024 + 1))


def test_browser_session_ciphertext_does_not_open_as_a_secret() -> None:
    # Auditoria de dezembro de 2026 (F-1824f194d4): o AAD era o mesmo nas duas tabelas, e a
    # referência da sessão ("browser-session:<alvo>") é um nome de segredo válido.
    box = SecretBox(os.urandom(32))
    ref = "browser-session:alvo"
    nonce, ciphertext = box.seal(ref, '{"cookies": []}', domain=BROWSER_SESSION_AAD)
    with pytest.raises(SecretDecryptionError):
        box.open(ref, box.key_id, nonce, ciphertext)
    assert box.open(ref, box.key_id, nonce, ciphertext, domain=BROWSER_SESSION_AAD)
    nonce, ciphertext = box.seal(ref, "segredo")
    with pytest.raises(SecretDecryptionError):
        box.open(ref, box.key_id, nonce, ciphertext, domain=BROWSER_SESSION_AAD)
