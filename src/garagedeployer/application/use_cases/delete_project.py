"""Use case: delete a project and cascade-clean its runtime resources."""

import logging
from uuid import UUID

from garagedeployer.domain.exceptions import ProjectNotFoundError
from garagedeployer.domain.models.service import ServiceType
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.ports.repository import ProjectRepository

logger = logging.getLogger(__name__)


class DeleteProject:
    """Deletes a project and tears down its Docker resources.

    Cleanup is best-effort: a dead Docker daemon must never make a project
    undeletable, so failures in deprovisioning or teardown are logged and the
    repository row is deleted regardless. Every Docker resource carries the
    `garagedeployer.project_id` label, so anything orphaned by a partial failure
    remains discoverable for manual cleanup.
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

    async def execute(self, project_id: UUID) -> None:
        """Delete the project with the given id, or raise ProjectNotFoundError."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        for service in project.services:
            if service.type != ServiceType.DATABASE:
                continue
            try:
                await self._database_provisioner.deprovision(service, project.id)
            except Exception:
                logger.warning(
                    "Failed to deprovision database service %s of project %s; "
                    "continuing with deletion",
                    service.id,
                    project_id,
                    exc_info=True,
                )

        try:
            await self._container_orchestrator.teardown_project(project.id)
        except Exception:
            logger.warning(
                "Failed to tear down Docker resources of project %s; "
                "continuing with deletion",
                project_id,
                exc_info=True,
            )

        await self._project_repository.delete(project_id)
