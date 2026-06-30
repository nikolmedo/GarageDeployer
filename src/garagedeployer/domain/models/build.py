"""Build domain model.

Phase 0 stub to be expanded with business logic in Phase 1.
"""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class BuildStatus(str, Enum):
    """Lifecycle status of a build."""

    QUEUED = "queued"
    BUILDING = "building"
    SUCCESS = "success"
    FAILED = "failed"


class Build(BaseModel):
    """A build of generated code into a deployable artifact."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    status: BuildStatus = BuildStatus.QUEUED
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
