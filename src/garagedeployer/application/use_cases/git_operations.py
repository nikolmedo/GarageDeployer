"""Use case: version-control operations over a project's workspace."""

from uuid import UUID

from garagedeployer.domain.exceptions import ProjectNotFoundError, WorkspaceNotFoundError
from garagedeployer.domain.models.vcs import CommitInfo, RepoStatus
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.version_control import VersionControl
from garagedeployer.domain.ports.workspace import Workspace


class GitOperations:
    """Status/diff/commit/log over a project workspace (init-on-first-commit)."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        workspace: Workspace,
        version_control: VersionControl,
    ) -> None:
        self._project_repository = project_repository
        self._workspace = workspace
        self._version_control = version_control

    async def status(self, project_id: UUID) -> RepoStatus:
        """Return repo status; `initialized=False` for missing workspace/repo."""
        await self._ensure_project(project_id)
        if not await self._workspace.exists(project_id):
            return RepoStatus(initialized=False, branch=None, clean=True, changes=[])
        return await self._version_control.status(self._workspace.root(project_id))

    async def diff(self, project_id: UUID, path: str | None = None) -> str:
        """Return the uncommitted diff ("" when there is no repo yet)."""
        await self._ensure_project(project_id)
        if not await self._workspace.exists(project_id):
            return ""
        return await self._version_control.diff(self._workspace.root(project_id), path)

    async def commit(
        self, project_id: UUID, message: str, paths: list[str] | None = None
    ) -> CommitInfo:
        """Commit workspace changes, initializing the repository on first use."""
        await self._ensure_project(project_id)
        if not await self._workspace.exists(project_id):
            raise WorkspaceNotFoundError(f"Project {project_id} has no workspace")
        root = self._workspace.root(project_id)
        if not await self._version_control.is_repo(root):
            await self._version_control.init(root)
        return await self._version_control.commit(root, message, paths)

    async def log(self, project_id: UUID, limit: int = 50) -> list[CommitInfo]:
        """Return recent commits, newest first ([] when there is no repo yet)."""
        await self._ensure_project(project_id)
        if not await self._workspace.exists(project_id):
            return []
        return await self._version_control.log(self._workspace.root(project_id), limit)

    async def _ensure_project(self, project_id: UUID) -> None:
        if await self._project_repository.get(project_id) is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")
