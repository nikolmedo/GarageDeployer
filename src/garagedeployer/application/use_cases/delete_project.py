"""Use case: delete a project."""

from uuid import UUID

from garagedeployer.domain.exceptions import ProjectNotFoundError
from garagedeployer.domain.ports.repository import ProjectRepository


class DeleteProject:
    """Deletes a project by id.

    Known gap: this does not cascade-clean any Docker resources (containers,
    networks, images) or database containers/secrets that may have been created
    for this project. Deprovisioning those is out of scope for this phase --
    see the DatabaseProvisioner port, which has no deprovision method (Phase 5).
    """

    def __init__(self, project_repository: ProjectRepository) -> None:
        self._project_repository = project_repository

    async def execute(self, project_id: UUID) -> None:
        """Delete the project with the given id, or raise ProjectNotFoundError."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")
        await self._project_repository.delete(project_id)
