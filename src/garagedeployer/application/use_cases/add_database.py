"""Use case: provision a database and attach it to a project as a service."""

from uuid import UUID

from garagedeployer.domain.exceptions import ProjectNotFoundError
from garagedeployer.domain.models.service import Service
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.repository import ProjectRepository


class AddDatabase:
    """Provisions a database of the given type and attaches it to a project.

    Provisioning is eager: the database container is created immediately on this
    call, not deferred to deploy time. `DatabaseProvisioner.provision()` is already
    idempotent, so a later deploy that re-provisions the same type is safe.
    """

    def __init__(
        self, project_repository: ProjectRepository, database_provisioner: DatabaseProvisioner
    ) -> None:
        self._project_repository = project_repository
        self._database_provisioner = database_provisioner

    async def execute(self, project_id: UUID, db_type: str) -> Service:
        """Provision a database and add it as a service on the project."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        service = await self._database_provisioner.provision(db_type, project.id)
        project.add_service(service)  # may raise DuplicateDatabaseTypeError
        await self._project_repository.save(project)
        return service
