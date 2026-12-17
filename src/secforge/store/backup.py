"""Backup e restauração da instalação local (ADR-0023).

O arquivo é um `.tar.gz` com:

- `secforge.db`: cópia consistente feita pela API de backup do SQLite (pode rodar com o
  servidor no ar; o WAL entra na cópia);
- `secret.key`: a chave dos segredos, salvo com `include_key=False` (ADR-0019);
- `evidence/`: evidências sanitizadas;
- `manifest.json`: versão, revisão do banco, `key_id` e SHA-256 de cada arquivo.

A restauração só escreve num diretório vazio, confere hashes e chave antes de qualquer
escrita definitiva e migra o banco para a revisão atual.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from secforge import __version__
from secforge.store import migrate
from secforge.store.db import DB_FILENAME, create_db_engine, prepare_data_dir
from secforge.store.secrets import KEY_FILENAME, SecretBox, load_or_create_key

MANIFEST = "manifest.json"
FORMAT = "secforge-ai-backup/v1"
EVIDENCE_DIR = "evidence"
MAX_MEMBERS = 100_000


class BackupError(RuntimeError):
    """Backup inválido, adulterado, incompatível ou destino não vazio."""


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    created_at: str
    db_revision: str | None
    includes_key: bool
    key_id: str
    files: int


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _secret_key_ids(db_path: Path) -> set[str]:
    conn = sqlite3.connect(db_path)
    try:
        return {row[0] for row in conn.execute("SELECT DISTINCT key_id FROM secrets")}
    finally:
        conn.close()


def create_backup(
    data_dir: Path,
    output: Path,
    *,
    include_key: bool = True,
    key_file: Path | None = None,
    now: datetime | None = None,
) -> BackupInfo:
    """Grava o backup em `output` (modo 0600). Não sobrescreve arquivo existente."""
    db_path = data_dir / DB_FILENAME
    if not db_path.is_file():
        raise BackupError(f"banco não encontrado: {db_path}")
    if output.exists():
        raise BackupError(f"o destino já existe: {output}")
    key = load_or_create_key(key_file or data_dir / KEY_FILENAME, create=False)
    key_id = SecretBox(key).key_id

    with tempfile.TemporaryDirectory(prefix="secforge-backup-") as tmp:
        staging = Path(tmp)
        snapshot = staging / DB_FILENAME
        source = sqlite3.connect(db_path)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            source.close()
            target.close()
        engine = create_db_engine(snapshot)
        revision = migrate.current_revision(engine)
        engine.dispose()
        if revision is None:
            raise BackupError("banco não inicializado; rode `secforge-ai db upgrade`")
        if _secret_key_ids(snapshot) - {key_id}:
            raise BackupError("há segredos cifrados com outra chave; o backup não restauraria")

        files: dict[str, Path] = {DB_FILENAME: snapshot}
        if include_key:
            files[KEY_FILENAME] = key_file or data_dir / KEY_FILENAME
        evidence = data_dir / EVIDENCE_DIR
        if evidence.is_dir():
            for path in sorted(evidence.rglob("*")):
                if path.is_symlink():
                    raise BackupError(f"link simbólico em evidências não é aceito: {path}")
                if path.is_file():
                    files[path.relative_to(data_dir).as_posix()] = path

        manifest: dict[str, Any] = {
            "format": FORMAT,
            "tool_version": __version__,
            "created_at": (now or datetime.now(UTC)).isoformat(),
            "db_revision": revision,
            "key_id": key_id,
            "includes_key": include_key,
            "files": {name: _sha256(path) for name, path in files.items()},
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as tar:
            data = json.dumps(manifest, indent=2, sort_keys=True).encode()
            info = tarfile.TarInfo(MANIFEST)
            info.size, info.mode = len(data), 0o600
            tar.addfile(info, io.BytesIO(data))
            for name, path in files.items():
                tar.add(path, arcname=name, recursive=False, filter=_normalize)
    return BackupInfo(
        path=output,
        created_at=manifest["created_at"],
        db_revision=revision,
        includes_key=include_key,
        key_id=key_id,
        files=len(files),
    )


def _normalize(info: tarfile.TarInfo) -> tarfile.TarInfo:
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mode = 0o600
    return info


def restore_backup(archive: Path, data_dir: Path, *, key_file: Path | None = None) -> BackupInfo:
    """Restaura num diretório vazio ou inexistente.

    Sem a chave no arquivo, exige `key_file` com o mesmo `key_id` do backup. Hash divergente,
    membro inesperado ou caminho inseguro abortam sem deixar nada em `data_dir`.
    """
    if data_dir.exists() and any(data_dir.iterdir()):
        raise BackupError(f"o diretório de destino não está vazio: {data_dir}")
    with tempfile.TemporaryDirectory(prefix="secforge-restore-") as tmp:
        staging = Path(tmp) / "data"
        staging.mkdir(mode=0o700)
        manifest = _extract(archive, staging)
        if manifest.get("format") != FORMAT:
            raise BackupError(f"formato de backup desconhecido: {manifest.get('format')!r}")
        expected: dict[str, str] = manifest["files"]
        present = {p.relative_to(staging).as_posix() for p in staging.rglob("*") if p.is_file()} - {
            MANIFEST
        }
        if present != set(expected):
            raise BackupError("conteúdo do backup não corresponde ao manifesto")
        for name, digest in expected.items():
            if _sha256(staging / name) != digest:
                raise BackupError(f"hash divergente em {name}: backup corrompido ou adulterado")

        if KEY_FILENAME in expected:
            (staging / KEY_FILENAME).chmod(0o600)
            key = load_or_create_key(staging / KEY_FILENAME, create=False)
        elif key_file is not None:
            key = load_or_create_key(key_file, create=False)
        else:
            raise BackupError("o backup não contém a chave; informe --key-file")
        if SecretBox(key).key_id != manifest["key_id"]:
            raise BackupError("a chave não corresponde à do backup (key_id diferente)")
        if KEY_FILENAME not in expected:
            fd = os.open(staging / KEY_FILENAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(key)

        db_path = prepare_data_dir(staging)
        engine = create_db_engine(db_path)
        migrate.upgrade(engine)  # backup de versão anterior sobe para a revisão atual
        revision = migrate.current_revision(engine)
        engine.dispose()

        data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        for item in staging.iterdir():
            shutil.move(str(item), data_dir / item.name)
        prepare_data_dir(data_dir)
    return BackupInfo(
        path=archive,
        created_at=str(manifest["created_at"]),
        db_revision=revision,
        includes_key=KEY_FILENAME in expected,
        key_id=str(manifest["key_id"]),
        files=len(expected),
    )


def _extract(archive: Path, staging: Path) -> dict[str, Any]:
    allowed_top = {MANIFEST, DB_FILENAME, KEY_FILENAME, EVIDENCE_DIR}
    try:
        with tarfile.open(archive, mode="r:gz") as tar:
            members = tar.getmembers()
            if len(members) > MAX_MEMBERS:
                raise BackupError("backup com arquivos demais")
            for member in members:
                top = member.name.split("/", 1)[0]
                if not (member.isfile() or member.isdir()) or top not in allowed_top:
                    raise BackupError(f"membro inesperado no backup: {member.name}")
            # filtro "data": recusa caminhos absolutos, `..`, links e permissões especiais.
            tar.extractall(staging, filter="data")
    except (tarfile.TarError, OSError) as exc:
        raise BackupError(f"backup ilegível: {exc}") from exc
    manifest_path = staging / MANIFEST
    if not manifest_path.is_file():
        raise BackupError("backup sem manifest.json")
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_path.unlink()
    return manifest
