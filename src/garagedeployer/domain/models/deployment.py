"""Deployment domain model."""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class DeploymentStatus(str, Enum):
    """Lifecycle status of a deployment."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    RUNNING = "running"
    FAILED = "failed"
    STOPPED = "stopped"


class Deployment(BaseModel):
    """A running (or attempted) deployment of a project's services.

    Immutable: a deployment is a point-in-time record. Changing its state means
    creating a new Deployment, not mutating an existing one.
    """

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    name: str
    status: DeploymentStatus = DeploymentStatus.PENDING
    container_refs: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
