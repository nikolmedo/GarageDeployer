"""Use case: retrieve a single project by id."""

from uuid import UUID

from garagedeployer.domain.exceptions import ProjectNotFoundError
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.ports.repository import ProjectRepository


class GetProject:
    """Retrieves a project by id, raising if it doesn't exist."""

    def __init__(self, project_repository: ProjectRepository) -> None:
        self._project_repository = project_repository

    async def execute(self, project_id: UUID) -> Project:
        """Return the project with the given id, or raise ProjectNotFoundError."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")
        return project
