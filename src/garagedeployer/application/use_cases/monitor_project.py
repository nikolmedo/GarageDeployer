"""Use case: read-only monitoring of a project's deployments, builds, and resources."""

from uuid import UUID

from garagedeployer.domain.exceptions import (
    BuildNotFoundError,
    GenerationNotFoundError,
    ProjectNotFoundError,
)
from garagedeployer.domain.models.build import Build
from garagedeployer.domain.models.deployment import Deployment
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.services.app_factory import AppFactory


class MonitorProject:
    """Read-only queries over deployments, builds, resource estimates, and databases.

    `get_connection_string` is a thin passthrough to `DatabaseProvisioner` living
    here (rather than injecting `DatabaseProvisioner` directly into the databases
    route) so that routes keep depending exclusively on use cases.
    """

    def __init__(
        self,
        project_repository: ProjectRepository,
        container_orchestrator: ContainerOrchestrator,
        database_provisioner: DatabaseProvisioner,
    ) -> None:
        self._project_repository = project_repository
        self._container_orchestrator = container_orchestrator
        self._database_provisioner = database_provisioner

    async def get_deployment_status(self, deployment_id: UUID) -> Deployment:
        """Return the current status of a deployment."""
        return await self._container_orchestrator.get_status(deployment_id)

    async def get_build_status(self, project_id: UUID, build_id: UUID) -> Build:
        """Return a specific build belonging to a project."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        build = next((b for b in project.builds if b.id == build_id), None)
        if build is None:
            raise BuildNotFoundError(f"No build {build_id} found in project {project_id}")
        return build

    async def get_resource_estimate(self, project_id: UUID) -> dict[str, int]:
        """Return the estimated CPU/memory needs of a project's services."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")
        return AppFactory.estimate_resources(project)

    async def get_connection_string(self, db_id: UUID) -> str:
        """Return the connection string for a provisioned database."""
        return await self._database_provisioner.get_connection_string(db_id)

    async def list_generations(self, project_id: UUID) -> list[Generation]:
        """Return every generation belonging to a project."""
        return (await self._get_project(project_id)).generations

    async def list_builds(self, project_id: UUID) -> list[Build]:
        """Return every build belonging to a project."""
        return (await self._get_project(project_id)).builds

    async def list_deployments(self, project_id: UUID) -> list[Deployment]:
        """Return the project's deployments as a list.

        The domain persists at most one deployment per project
        (`Project.current_deployment` is one-to-one), so this is a 0-or-1 list --
        shaped as a list so the API contract won't break if history is added.
        """
        project = await self._get_project(project_id)
        return [project.current_deployment] if project.current_deployment else []

    async def _get_project(self, project_id: UUID) -> Project:
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")
        return project

    async def get_generation(self, project_id: UUID, generation_id: UUID) -> Generation:
        """Return a specific generation belonging to a project."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        generation = next((g for g in project.generations if g.id == generation_id), None)
        if generation is None:
            raise GenerationNotFoundError(
                f"No generation {generation_id} found in project {project_id}"
            )
        return generation
