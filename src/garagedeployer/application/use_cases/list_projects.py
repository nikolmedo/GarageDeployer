"""Use case: list every known project."""

from garagedeployer.domain.models.project import Project
from garagedeployer.domain.ports.repository import ProjectRepository


class ListProjects:
    """Lists all projects known to the repository."""

    def __init__(self, project_repository: ProjectRepository) -> None:
        self._project_repository = project_repository

    async def execute(self) -> list[Project]:
        """Return every persisted project."""
        return await self._project_repository.list_all()
