"""Round-trip tests for BackupManager (Phase 8, Part D)."""

from pathlib import Path

import pytest

from garagedeployer.infrastructure.backup.manager import BackupManager, RestoreError


async def test_backup_restore_round_trip_is_byte_identical(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_path = data_dir / "garagedeployer.db"
    secrets_path = data_dir / "secrets.enc.json"
    db_path.write_bytes(b"SQLITE-DB-BYTES-\x00\x01\x02")
    secrets_path.write_text('{"key": "encrypted-value"}')

    manager = BackupManager(db_path, secrets_path, tmp_path / "backups")

    archive = await manager.create_backup()
    assert archive.exists()
    assert archive.name.startswith("garagedeployer-backup-")
    assert archive.name.endswith(".tar.gz")

    # Corrupt/remove the originals, then restore.
    db_path.write_bytes(b"corrupted")
    secrets_path.unlink()

    await manager.restore_backup(archive)

    assert db_path.read_bytes() == b"SQLITE-DB-BYTES-\x00\x01\x02"
    assert secrets_path.read_text() == '{"key": "encrypted-value"}'


async def test_restore_raises_on_non_tar_archive(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    not_an_archive = tmp_path / "notes.txt"
    not_an_archive.write_text("this is not a tar.gz")

    manager = BackupManager(
        data_dir / "garagedeployer.db", data_dir / "secrets.enc.json", tmp_path / "backups"
    )

    with pytest.raises(RestoreError):
        await manager.restore_backup(not_an_archive)


async def test_restore_raises_on_missing_archive(tmp_path: Path) -> None:
    manager = BackupManager(
        tmp_path / "garagedeployer.db", tmp_path / "secrets.enc.json", tmp_path / "backups"
    )
    with pytest.raises(RestoreError):
        await manager.restore_backup(tmp_path / "does-not-exist.tar.gz")
