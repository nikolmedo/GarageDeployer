"""Port for version-control operations on a project workspace."""

from abc import ABC, abstractmethod
from pathlib import Path

from garagedeployer.domain.models.vcs import CommitInfo, RepoStatus


class VersionControl(ABC):
    """Boundary for version-controlling a project's working tree.

    All operations take the repository directory explicitly (obtained from
    `Workspace.root()`), keeping this port stateless.

    Pushing to remotes is deliberately OUT of scope for the MVP -- credential
    management is a separate design. A `push()` method is reserved for a later
    phase.
    """

    @abstractmethod
    async def is_repo(self, path: Path) -> bool:
        """Return True if `path` is the root of an initialized repository."""
        ...

    @abstractmethod
    async def init(self, path: Path) -> None:
        """Initialize a new repository at `path`."""
        ...

    @abstractmethod
    async def status(self, path: Path) -> RepoStatus:
        """Return the repository's working-tree status."""
        ...

    @abstractmethod
    async def diff(self, path: Path, file_path: str | None = None) -> str:
        """Return a unified diff of uncommitted changes (optionally one file)."""
        ...

    @abstractmethod
    async def commit(
        self, path: Path, message: str, paths: list[str] | None = None
    ) -> CommitInfo:
        """Stage `paths` (or everything when None) and commit.

        Raises `NothingToCommitError` when the working tree has no changes.
        """
        ...

    @abstractmethod
    async def log(self, path: Path, limit: int = 50) -> list[CommitInfo]:
        """Return the most recent commits, newest first ([] for empty/no repo)."""
        ...

    @abstractmethod
    async def clone(self, url: str, dest: Path, depth: int | None = None) -> None:
        """Clone a remote repository into `dest` (shallow when `depth` is set)."""
        ...
