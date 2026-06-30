"""Project domain model.

Phase 0 stub to be expanded with business logic in Phase 1.
"""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ProjectStatus(str, Enum):
    """Lifecycle status of a project."""

    DRAFT = "draft"
    GENERATING = "generating"
    BUILDING = "building"
    DEPLOYED = "deployed"
    FAILED = "failed"
    STOPPED = "stopped"


class Project(BaseModel):
    """A user-defined project to be generated, built, and deployed."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    status: ProjectStatus = ProjectStatus.DRAFT
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
