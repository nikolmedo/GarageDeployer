"""Port for provisioning databases as services for a project."""

from abc import ABC, abstractmethod
from uuid import UUID

from garagedeployer.domain.models.service import Service


class DatabaseProvisioner(ABC):
    """Boundary for provisioning and connecting to project databases."""

    @abstractmethod
    async def provision(self, db_type: str, project_id: UUID) -> Service:
        """Provision a database of the given type for a project."""
        ...

    @abstractmethod
    async def get_connection_string(self, db_id: UUID) -> str:
        """Retrieve the connection string for a provisioned database."""
        ...

    @abstractmethod
    async def deprovision(self, service: Service, project_id: UUID) -> None:
        """Tear down a provisioned database: its container, secret, and on-disk data.

        Takes the full Service (not just an id) so cleanup can be derived from
        deterministic resource names and survive an already-removed container.
        Implementations must be idempotent: already-missing resources are no-ops.
        """
        ...
