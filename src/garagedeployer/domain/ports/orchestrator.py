"""Port for orchestrating container deployments."""

from abc import ABC, abstractmethod
from uuid import UUID

from garagedeployer.domain.models.deployment import Deployment
from garagedeployer.domain.models.project import Project


class ContainerOrchestrator(ABC):
    """Boundary for deploying and managing containerized projects."""

    @abstractmethod
    async def deploy(self, project: Project) -> Deployment:
        """Deploy a project and return the resulting deployment."""
        ...

    @abstractmethod
    async def stop(self, deployment_id: UUID) -> None:
        """Stop a running deployment."""
        ...

    @abstractmethod
    async def get_status(self, deployment_id: UUID) -> Deployment:
        """Retrieve the current status of a deployment."""
        ...

    @abstractmethod
    async def create_network(self, project_id: UUID) -> str:
        """Create an isolated network for a project and return its identifier."""
        ...

    @abstractmethod
    async def teardown_project(self, project_id: UUID) -> None:
        """Remove every container and network belonging to a project.

        Implementations must be idempotent: already-removed resources are no-ops.
        """
        ...
