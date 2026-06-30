"""Deployment domain model.

Phase 0 stub to be expanded with business logic in Phase 1.
"""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class DeploymentStatus(str, Enum):
    """Lifecycle status of a deployment."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    RUNNING = "running"
    FAILED = "failed"
    STOPPED = "stopped"


class Deployment(BaseModel):
    """A running (or attempted) deployment of a project's services."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    status: DeploymentStatus = DeploymentStatus.PENDING
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
