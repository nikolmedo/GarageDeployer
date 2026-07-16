"""Use case: deprovision a database and detach it from its project."""

from uuid import UUID

from garagedeployer.domain.exceptions import DatabaseNotFoundError
from garagedeployer.domain.models.service import ServiceType
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.repository import ProjectRepository


class RemoveDatabase:
    """Tears down a provisioned database and removes its service from the project.

    The route exposes only the database (service) id, so the owning project is
    found by scanning `list_all()` -- acceptable for this single-node MVP, where
    project counts are small; a dedicated repository lookup can replace the scan
    if that ever changes.
    """

    def __init__(
        self, project_repository: ProjectRepository, database_provisioner: DatabaseProvisioner
    ) -> None:
        self._project_repository = project_repository
        self._database_provisioner = database_provisioner

    async def execute(self, db_id: UUID) -> None:
        """Deprovision the database with the given service id."""
        for project in await self._project_repository.list_all():
            for service in project.services:
                if service.id == db_id and service.type == ServiceType.DATABASE:
                    await self._database_provisioner.deprovision(service, project.id)
                    project.remove_service(db_id)
                    await self._project_repository.save(project)
                    return
        raise DatabaseNotFoundError(f"No database found with id {db_id}")
