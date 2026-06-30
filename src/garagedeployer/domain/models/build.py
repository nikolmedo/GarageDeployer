"""Build domain model."""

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
    project_id: UUID
    name: str
    status: BuildStatus = BuildStatus.QUEUED
    logs: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def append_log(self, line: str) -> None:
        """Append a line to the build log."""
        self.logs.append(line)

    def get_logs(self) -> list[str]:
        """Return a copy of the build logs."""
        return list(self.logs)
