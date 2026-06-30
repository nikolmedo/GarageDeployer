"""Port for building generated code into deployable artifacts."""

from abc import ABC, abstractmethod
from uuid import UUID

from garagedeployer.domain.models.build import Build
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import Project


class BuildPipeline(ABC):
    """Boundary for turning generated code into a build artifact."""

    @abstractmethod
    async def build(self, project: Project, code: Generation) -> Build:
        """Build generated code for a project and return the resulting build."""
        ...

    @abstractmethod
    async def get_logs(self, build_id: UUID) -> list[str]:
        """Retrieve the log lines produced by a build."""
        ...
