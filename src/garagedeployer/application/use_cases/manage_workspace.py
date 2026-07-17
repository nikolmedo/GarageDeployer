"""Use case: browse and edit a project's persistent workspace files."""

from uuid import UUID

from garagedeployer.domain.exceptions import GenerationNotFoundError, ProjectNotFoundError
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.workspace import FileEntry
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.workspace import Workspace


class ManageWorkspace:
    """Lists, reads, writes, and deletes files inside a project workspace."""

    def __init__(self, project_repository: ProjectRepository, workspace: Workspace) -> None:
        self._project_repository = project_repository
        self._workspace = workspace

    async def list_files(self, project_id: UUID) -> list[FileEntry]:
        """Return every workspace file for a project ([] before materialization)."""
        await self._get_project(project_id)
        if not await self._workspace.exists(project_id):
            # A project that was never materialized/imported simply has no files
            # yet -- an empty tree, not an error, so the editor can still open.
            return []
        return await self._workspace.list_files(project_id)

    async def read_file(self, project_id: UUID, path: str) -> str:
        """Return the text content of one workspace file."""
        await self._get_project(project_id)
        return await self._workspace.read_file(project_id, path)

    async def write_file(self, project_id: UUID, path: str, content: str) -> None:
        """Create or overwrite one workspace file."""
        await self._get_project(project_id)
        if not await self._workspace.exists(project_id):
            # First write bootstraps the workspace (e.g. a fresh DRAFT project).
            await self._workspace.materialize(project_id, {})
        await self._workspace.write_file(project_id, path, content)

    async def delete_file(self, project_id: UUID, path: str) -> None:
        """Delete one workspace file."""
        await self._get_project(project_id)
        await self._workspace.delete_file(project_id, path)

    async def materialize_generation(
        self, project_id: UUID, generation_id: UUID
    ) -> list[FileEntry]:
        """Write a generation's `result_code` into the workspace (backfill).

        Lets older projects -- generated before persistent workspaces existed --
        populate a workspace from their stored generation.
        """
        project = await self._get_project(project_id)
        generation = next((g for g in project.generations if g.id == generation_id), None)
        if generation is None:
            raise GenerationNotFoundError(
                f"No generation {generation_id} found in project {project_id}"
            )
        await self._workspace.materialize(project_id, generation.result_code)
        return await self._workspace.list_files(project_id)

    async def _get_project(self, project_id: UUID) -> Project:
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")
        return project
