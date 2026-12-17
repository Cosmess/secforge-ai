from __future__ import annotations

import io
import json
import stat
import tarfile
from pathlib import Path

import pytest

from secforge.store import Project, Store
from secforge.store.backup import BackupError, create_backup, restore_backup
from secforge.store.secrets import KEY_FILENAME, SecretKeyError
from tests.conftest import NOW

ACTOR = "operator"


@pytest.fixture
def populated(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    store = Store.open(data)
    store.create_project(Project(id="proj-1", name="Projeto", created_at=NOW), actor=ACTOR)
    store.put_secret("api-key", "s3cr3t-valor", at=NOW, actor=ACTOR)
    store.close()
    evidence = data / "evidence" / "a-1"
    evidence.mkdir(parents=True)
    (evidence / "t1.json").write_text('{"ok": true}', encoding="utf-8")
    return data


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_round_trip_keeps_data_secrets_and_evidence(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "bk" / "backup.tar.gz"
    info = create_backup(populated, archive)
    assert info.includes_key
    assert info.files == 3
    assert _mode(archive) == 0o600

    target = tmp_path / "restored"
    restored = restore_backup(archive, target)
    assert restored.key_id == info.key_id
    assert _mode(target) == 0o700
    assert _mode(target / KEY_FILENAME) == 0o600
    assert _mode(target / "secforge.db") == 0o600
    assert (target / "evidence" / "a-1" / "t1.json").read_text(encoding="utf-8") == '{"ok": true}'

    store = Store.open(target)
    try:
        assert [p.id for p in store.list_projects()] == ["proj-1"]
        assert store.resolve_secret("api-key") == "s3cr3t-valor"
    finally:
        store.close()


def test_backup_works_while_store_is_open(populated: Path, tmp_path: Path) -> None:
    store = Store.open(populated)
    try:
        store.create_project(Project(id="proj-2", name="Outro", created_at=NOW), actor=ACTOR)
        archive = tmp_path / "live.tar.gz"
        create_backup(populated, archive)
    finally:
        store.close()
    restore_backup(archive, tmp_path / "r")
    store = Store.open(tmp_path / "r")
    try:
        assert {p.id for p in store.list_projects()} == {"proj-1", "proj-2"}
    finally:
        store.close()


def test_backup_without_key_needs_matching_key_file(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "nokey.tar.gz"
    info = create_backup(populated, archive, include_key=False)
    with tarfile.open(archive) as tar:
        assert KEY_FILENAME not in tar.getnames()

    with pytest.raises(BackupError, match="--key-file"):
        restore_backup(archive, tmp_path / "a")
    assert not (tmp_path / "a").exists()

    other = Store.open(tmp_path / "other")
    other.put_secret("x", "y", at=NOW, actor=ACTOR)
    other.close()
    with pytest.raises(BackupError, match="key_id"):
        restore_backup(archive, tmp_path / "b", key_file=tmp_path / "other" / KEY_FILENAME)

    restored = restore_backup(archive, tmp_path / "c", key_file=populated / KEY_FILENAME)
    assert restored.key_id == info.key_id
    assert not restored.includes_key
    store = Store.open(tmp_path / "c")
    try:
        assert store.resolve_secret("api-key") == "s3cr3t-valor"
    finally:
        store.close()


def test_restore_refuses_non_empty_target(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "b.tar.gz"
    create_backup(populated, archive)
    with pytest.raises(BackupError, match="não está vazio"):
        restore_backup(archive, populated)


def test_backup_never_overwrites(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "b.tar.gz"
    archive.write_bytes(b"x")
    with pytest.raises(BackupError, match="já existe"):
        create_backup(populated, archive)


def test_backup_refuses_missing_db_or_key(tmp_path: Path, populated: Path) -> None:
    with pytest.raises(BackupError, match="banco não encontrado"):
        create_backup(tmp_path / "nada", tmp_path / "x.tar.gz")
    (populated / KEY_FILENAME).unlink()
    with pytest.raises(SecretKeyError):
        create_backup(populated, tmp_path / "y.tar.gz")


def _rewrite(archive: Path, out: Path, mutate: dict[str, bytes | None]) -> None:
    """Copia o arquivo trocando (bytes) ou removendo (None) membros; nomes novos são adicionados."""
    with tarfile.open(archive) as src, tarfile.open(out, "w:gz") as dst:
        names = set()
        for member in src.getmembers():
            names.add(member.name)
            if member.name in mutate:
                data = mutate[member.name]
                if data is None:
                    continue
                member.size = len(data)
                dst.addfile(member, io.BytesIO(data))
            else:
                dst.addfile(member, src.extractfile(member) if member.isfile() else None)
        for name, data in mutate.items():
            if name not in names and data is not None:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                dst.addfile(info, io.BytesIO(data))


def test_restore_detects_tampering(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "b.tar.gz"
    create_backup(populated, archive)
    bad = tmp_path / "bad.tar.gz"
    _rewrite(archive, bad, {"evidence/a-1/t1.json": b'{"ok": false}'})
    with pytest.raises(BackupError, match="hash divergente"):
        restore_backup(bad, tmp_path / "r")
    assert not (tmp_path / "r").exists()


def test_restore_rejects_unlisted_and_unexpected_members(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "b.tar.gz"
    create_backup(populated, archive)
    extra = tmp_path / "extra.tar.gz"
    _rewrite(archive, extra, {"evidence/plantado.txt": b"x"})
    with pytest.raises(BackupError, match="manifesto"):
        restore_backup(extra, tmp_path / "r1")
    odd = tmp_path / "odd.tar.gz"
    _rewrite(archive, odd, {"outro.sh": b"echo"})
    with pytest.raises(BackupError, match="membro inesperado"):
        restore_backup(odd, tmp_path / "r2")


@pytest.mark.parametrize("name", ["../fora.txt", "/abs.txt", "evidence/../../fora.txt"])
def test_restore_rejects_path_traversal(populated: Path, tmp_path: Path, name: str) -> None:
    archive = tmp_path / "b.tar.gz"
    create_backup(populated, archive)
    evil = tmp_path / "evil.tar.gz"
    _rewrite(archive, evil, {name: b"x"})
    with pytest.raises(BackupError):
        restore_backup(evil, tmp_path / "r")
    assert not (tmp_path / "fora.txt").exists()


def test_restore_rejects_symlink(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "b.tar.gz"
    create_backup(populated, archive)
    evil = tmp_path / "link.tar.gz"
    with tarfile.open(archive) as src, tarfile.open(evil, "w:gz") as dst:
        for member in src.getmembers():
            dst.addfile(member, src.extractfile(member) if member.isfile() else None)
        link = tarfile.TarInfo("evidence/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        dst.addfile(link)
    with pytest.raises(BackupError, match="membro inesperado"):
        restore_backup(evil, tmp_path / "r")


def test_restore_rejects_unknown_format_and_garbage(populated: Path, tmp_path: Path) -> None:
    archive = tmp_path / "b.tar.gz"
    create_backup(populated, archive)
    with tarfile.open(archive) as tar:
        member = tar.extractfile("manifest.json")
        assert member is not None
        manifest = json.loads(member.read())
    manifest["format"] = "outro/v9"
    wrong = tmp_path / "wrong.tar.gz"
    _rewrite(archive, wrong, {"manifest.json": json.dumps(manifest).encode()})
    with pytest.raises(BackupError, match="formato"):
        restore_backup(wrong, tmp_path / "r1")

    garbage = tmp_path / "garbage.tar.gz"
    garbage.write_bytes(b"not a tarball")
    with pytest.raises(BackupError, match="ilegível"):
        restore_backup(garbage, tmp_path / "r2")

    no_manifest = tmp_path / "nomanifest.tar.gz"
    _rewrite(archive, no_manifest, {"manifest.json": None})
    with pytest.raises(BackupError, match="manifest"):
        restore_backup(no_manifest, tmp_path / "r3")
