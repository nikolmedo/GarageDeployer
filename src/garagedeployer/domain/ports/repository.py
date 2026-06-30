"""Port for persisting and retrieving projects."""

from abc import ABC, abstractmethod
from uuid import UUID

from garagedeployer.domain.models.project import Project


class ProjectRepository(ABC):
    """Persistence boundary for Project aggregates."""

    @abstractmethod
    async def save(self, project: Project) -> None:
        """Persist a project, creating or updating it."""
        ...

    @abstractmethod
    async def get(self, project_id: UUID) -> Project | None:
        """Retrieve a project by id, or None if not found."""
        ...

    @abstractmethod
    async def list_all(self) -> list[Project]:
        """Retrieve all projects."""
        ...

    @abstractmethod
    async def delete(self, project_id: UUID) -> None:
        """Delete a project by id."""
        ...
