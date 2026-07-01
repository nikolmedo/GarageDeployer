"""Use case: stop a running deployment."""

from uuid import UUID

from garagedeployer.domain.models.deployment import Deployment
from garagedeployer.domain.models.project import ProjectStatus
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.ports.repository import ProjectRepository


class StopDeployment:
    """Stops a deployment's containers and marks its project as STOPPED."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        container_orchestrator: ContainerOrchestrator,
    ) -> None:
        self._project_repository = project_repository
        self._container_orchestrator = container_orchestrator

    async def execute(self, deployment_id: UUID) -> Deployment:
        """Stop the given deployment and transition its project to STOPPED."""
        await self._container_orchestrator.stop(deployment_id)
        status = await self._container_orchestrator.get_status(deployment_id)

        project = await self._project_repository.get(status.project_id)
        if project is not None:
            try:
                project.transition_to(ProjectStatus.STOPPED)
            except Exception:
                pass  # best-effort; if already STOPPED or transition invalid, ignore
            await self._project_repository.save(project)
        return status
