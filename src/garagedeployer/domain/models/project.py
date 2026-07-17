"""Project domain model."""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from garagedeployer.domain.exceptions import (
    DuplicateDatabaseTypeError,
    InvalidStatusTransitionError,
    ProjectNotDeployableError,
    ServiceNotFoundError,
)
from garagedeployer.domain.models.build import Build
from garagedeployer.domain.models.deployment import Deployment
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.service import Service, ServiceType


class ProjectStatus(str, Enum):
    """Lifecycle status of a project."""

    DRAFT = "draft"
    GENERATING = "generating"
    BUILDING = "building"
    DEPLOYED = "deployed"
    FAILED = "failed"
    STOPPED = "stopped"


_ALLOWED_TRANSITIONS: dict[ProjectStatus, set[ProjectStatus]] = {
    # DRAFT -> BUILDING supports imported projects (git clone), which have a
    # workspace but never went through a code generation.
    ProjectStatus.DRAFT: {ProjectStatus.GENERATING, ProjectStatus.BUILDING},
    ProjectStatus.GENERATING: {ProjectStatus.BUILDING, ProjectStatus.FAILED},
    ProjectStatus.BUILDING: {ProjectStatus.DEPLOYED, ProjectStatus.FAILED},
    ProjectStatus.DEPLOYED: {ProjectStatus.STOPPED, ProjectStatus.FAILED},
    ProjectStatus.FAILED: {ProjectStatus.GENERATING, ProjectStatus.BUILDING},
    ProjectStatus.STOPPED: {ProjectStatus.BUILDING, ProjectStatus.GENERATING},
}


class Project(BaseModel):
    """A user-defined project to be generated, built, and deployed."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    status: ProjectStatus = ProjectStatus.DRAFT
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    services: list[Service] = Field(default_factory=list)
    current_deployment: Deployment | None = None
    builds: list[Build] = Field(default_factory=list)
    generations: list[Generation] = Field(default_factory=list)

    def transition_to(self, new_status: ProjectStatus) -> None:
        """Move the project to a new lifecycle status, enforcing the allowed graph."""
        if new_status not in _ALLOWED_TRANSITIONS.get(self.status, set()):
            raise InvalidStatusTransitionError(
                f"Cannot transition project {self.id} from {self.status} to {new_status}"
            )
        self.status = new_status

    def add_service(self, service: Service) -> None:
        """Add a service to the project, rejecting duplicate database types."""
        if service.db_type is not None and any(
            existing.db_type == service.db_type for existing in self.services
        ):
            raise DuplicateDatabaseTypeError(
                f"Project {self.id} already has a service with db_type {service.db_type}"
            )
        self.services.append(service)

    def remove_service(self, service_id: UUID) -> None:
        """Remove a service from the project by id."""
        for service in self.services:
            if service.id == service_id:
                self.services.remove(service)
                return
        raise ServiceNotFoundError(f"Service {service_id} not found in project {self.id}")

    def validate_deployable(self) -> None:
        """Raise ProjectNotDeployableError if the project is not ready to deploy."""
        if not any(s.type == ServiceType.WEB_APP for s in self.services):
            raise ProjectNotDeployableError(f"Project {self.id} has no web_app service")

    def is_deployable(self) -> bool:
        """Return True if the project passes deployability validation."""
        try:
            self.validate_deployable()
            return True
        except ProjectNotDeployableError:
            return False

    def mark_for_deployment(self) -> None:
        """Validate deployability and transition the project into BUILDING."""
        self.validate_deployable()
        self.transition_to(ProjectStatus.BUILDING)
