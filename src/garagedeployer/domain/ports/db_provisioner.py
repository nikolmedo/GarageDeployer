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
