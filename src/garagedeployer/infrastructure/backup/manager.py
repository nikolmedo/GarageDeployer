"""tar.gz backup/restore of the SQLite database and encrypted secrets file.

Scope (deliberate):
- INCLUDES the SQLite database file and the Fernet-encrypted secrets JSON file.
- EXCLUDES `builds_dir` (a regenerable build-context cache -- generated source
  round-trips via `Generation.result_code` in SQLite) and `databases_dir` (live
  provisioned-database data directories -- copying a running engine's data files
  without its own dump tool isn't safe/consistent).

Requires Python 3.12+ for `tarfile.extractall(filter="data")`, the safe extraction
filter (rejects absolute paths / traversal). The project targets >=3.12.
"""

import asyncio
import tarfile
from datetime import UTC, datetime
from pathlib import Path

from garagedeployer.domain.exceptions import DomainError


class BackupError(DomainError):
    """Raised when creating a backup archive fails."""


class RestoreError(DomainError):
    """Raised when restoring from a backup archive fails."""


class BackupManager:
    """Creates and restores tar.gz archives of the database and secrets file."""

    def __init__(self, database_path: Path, secrets_file: Path, backups_dir: Path) -> None:
        self._database_path = database_path
        self._secrets_file = secrets_file
        self._backups_dir = backups_dir

    async def create_backup(self) -> Path:
        """Archive the database and secrets file; return the archive path."""

        def _create() -> Path:
            self._backups_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
            archive_path = self._backups_dir / f"garagedeployer-backup-{timestamp}.tar.gz"
            try:
                with tarfile.open(archive_path, "w:gz") as tar:
                    if self._database_path.exists():
                        tar.add(self._database_path, arcname=self._database_path.name)
                    if self._secrets_file.exists():
                        tar.add(self._secrets_file, arcname=self._secrets_file.name)
            except Exception as exc:
                raise BackupError(f"Failed to create backup: {exc}") from exc
            return archive_path

        return await asyncio.to_thread(_create)

    async def restore_backup(self, archive_path: Path) -> None:
        """Extract a backup archive back into the database file's directory."""

        def _restore() -> None:
            if not archive_path.exists() or not tarfile.is_tarfile(archive_path):
                raise RestoreError(f"Not a valid backup archive: {archive_path}")
            try:
                with tarfile.open(archive_path, "r:gz") as tar:
                    tar.extractall(
                        path=self._database_path.parent,
                        filter="data",  # Python 3.12+ safe extraction filter
                    )
            except RestoreError:
                raise
            except Exception as exc:
                raise RestoreError(f"Failed to restore backup: {exc}") from exc

        await asyncio.to_thread(_restore)
