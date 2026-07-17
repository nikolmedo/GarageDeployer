"""Local-filesystem implementation of the Workspace port.

Design notes:

- **Persistent working trees.** Each project owns `{projects_dir}/{project_id}` --
  a real directory that can be edited, git-versioned, and copied into build
  contexts. This is the primary source of truth for a project's code once it
  exists; `Generation.result_code` becomes history.
- **`.git/` is invisible.** Listings skip it and read/write/delete of any path
  under it behave as if the path does not exist -- the git working metadata is
  only ever touched through the VersionControl port.
- **Text-only, bounded reads.** `read_file` rejects files above 2 MiB
  (`FileTooLargeError`) and non-UTF-8 content (`BinaryFileError`) with typed
  domain exceptions, mapped to HTTP 415 at the API boundary.
- **Sync I/O behind async methods.** Files here are small (source code); plain
  blocking I/O inside the event loop is the same trade-off the persistence and
  build adapters already make for short operations.
"""

import shutil
import stat
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from garagedeployer.domain.exceptions import (
    BinaryFileError,
    FileNotInWorkspaceError,
    FileTooLargeError,
    WorkspaceNotFoundError,
)
from garagedeployer.domain.models.workspace import FileEntry
from garagedeployer.domain.ports.workspace import Workspace
from garagedeployer.infrastructure.workspace.paths import safe_join

_MAX_FILE_SIZE_BYTES = 2 * 1024 * 1024  # 2 MiB
_VCS_DIR = ".git"


def _rmtree_force(path: Path) -> None:
    """shutil.rmtree that clears read-only bits (git objects on Windows)."""

    def _onexc(func: Callable[[str], object], target: str, exc: BaseException) -> None:
        Path(target).chmod(stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onexc=_onexc)


class LocalWorkspace(Workspace):
    """Stores each project's working tree under `{projects_dir}/{project_id}`."""

    def __init__(self, projects_dir: Path) -> None:
        self._projects_dir = projects_dir

    def root(self, project_id: UUID) -> Path:
        return self._projects_dir / str(project_id)

    async def exists(self, project_id: UUID) -> bool:
        return self.root(project_id).is_dir()

    async def materialize(self, project_id: UUID, files: dict[str, str]) -> None:
        root = self.root(project_id)
        root.mkdir(parents=True, exist_ok=True)
        for rel_path, content in files.items():
            target = safe_join(root, rel_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    async def list_files(self, project_id: UUID) -> list[FileEntry]:
        root = self.root(project_id)
        if not root.is_dir():
            raise WorkspaceNotFoundError(f"Project {project_id} has no workspace")
        entries: list[FileEntry] = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if _VCS_DIR in rel.parts:
                continue
            entries.append(FileEntry(path=rel.as_posix(), size=path.stat().st_size))
        entries.sort(key=lambda entry: entry.path)
        return entries

    async def read_file(self, project_id: UUID, path: str) -> str:
        target = self._resolve_existing(project_id, path)
        if target.stat().st_size > _MAX_FILE_SIZE_BYTES:
            raise FileTooLargeError(
                f"File {path!r} exceeds the {_MAX_FILE_SIZE_BYTES // (1024 * 1024)} MiB read cap"
            )
        try:
            return target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise BinaryFileError(f"File {path!r} is not UTF-8 text") from exc

    async def write_file(self, project_id: UUID, path: str, content: str) -> None:
        root = self.root(project_id)
        if not root.is_dir():
            raise WorkspaceNotFoundError(f"Project {project_id} has no workspace")
        target = safe_join(root, path)
        self._reject_vcs_path(root, target, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    async def delete_file(self, project_id: UUID, path: str) -> None:
        target = self._resolve_existing(project_id, path)
        target.unlink()

    async def remove(self, project_id: UUID) -> None:
        root = self.root(project_id)
        if root.is_dir():
            _rmtree_force(root)

    def _resolve_existing(self, project_id: UUID, path: str) -> Path:
        """Resolve a relative path to an existing regular file (or raise 404-ish)."""
        root = self.root(project_id)
        if not root.is_dir():
            raise WorkspaceNotFoundError(f"Project {project_id} has no workspace")
        target = safe_join(root, path)
        self._reject_vcs_path(root, target, path)
        if not target.is_file():
            raise FileNotInWorkspaceError(f"No file {path!r} in project {project_id}")
        return target

    @staticmethod
    def _reject_vcs_path(root: Path, target: Path, path: str) -> None:
        """Treat anything under `.git/` as nonexistent."""
        rel_parts = target.relative_to(root.resolve()).parts
        if rel_parts and rel_parts[0] == _VCS_DIR:
            raise FileNotInWorkspaceError(f"No file {path!r} in workspace")
