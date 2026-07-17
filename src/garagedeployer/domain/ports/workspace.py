"""Port for a project's persistent on-disk workspace (working tree)."""

from abc import ABC, abstractmethod
from pathlib import Path
from uuid import UUID

from garagedeployer.domain.models.workspace import FileEntry


class Workspace(ABC):
    """Boundary for reading and writing a project's persistent working tree.

    All `path` arguments are POSIX-style paths relative to the workspace root.
    Implementations MUST reject paths that escape the workspace (path traversal)
    and MUST treat the version-control metadata directory (`.git/`) as invisible.
    """

    @abstractmethod
    def root(self, project_id: UUID) -> Path:
        """Return the absolute directory that holds the project's working tree.

        Pure path computation -- the directory may not exist yet.
        """
        ...

    @abstractmethod
    async def exists(self, project_id: UUID) -> bool:
        """Return True if the project's workspace directory exists on disk."""
        ...

    @abstractmethod
    async def materialize(self, project_id: UUID, files: dict[str, str]) -> None:
        """Write a path -> content map into the workspace, creating it if needed.

        Existing files not present in `files` are left untouched.
        """
        ...

    @abstractmethod
    async def list_files(self, project_id: UUID) -> list[FileEntry]:
        """List every file in the workspace (excluding `.git/`), sorted by path."""
        ...

    @abstractmethod
    async def read_file(self, project_id: UUID, path: str) -> str:
        """Return the UTF-8 text content of a workspace file.

        Raises `WorkspaceNotFoundError` / `FileNotInWorkspaceError` when the
        workspace or file is missing, `BinaryFileError` for non-text content,
        and `FileTooLargeError` for files above the implementation's size cap.
        """
        ...

    @abstractmethod
    async def write_file(self, project_id: UUID, path: str, content: str) -> None:
        """Write UTF-8 text content to a workspace file, creating parents as needed."""
        ...

    @abstractmethod
    async def delete_file(self, project_id: UUID, path: str) -> None:
        """Delete a single workspace file. Raises if the file does not exist."""
        ...

    @abstractmethod
    async def remove(self, project_id: UUID) -> None:
        """Delete the entire workspace directory (best-effort no-op if missing)."""
        ...
