"""Use case: create a new project, optionally with an initial set of services."""

from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.services.app_factory import AppFactory


class CreateProject:
    """Creates a new project in DRAFT status and persists it."""

    def __init__(self, project_repository: ProjectRepository) -> None:
        self._project_repository = project_repository

    async def execute(self, name: str, services: list[Service] | None = None) -> Project:
        """Create a project, attach any initial services, and persist it."""
        project = AppFactory.create_new_project(name)
        for service in services or []:
            project.add_service(service)  # may raise DuplicateDatabaseTypeError
        await self._project_repository.save(project)
        return project
