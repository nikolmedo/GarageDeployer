"""Port for building generated code into deployable artifacts."""

from abc import ABC, abstractmethod
from uuid import UUID

from garagedeployer.domain.models.build import Build
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import Project


class BuildPipeline(ABC):
    """Boundary for turning generated code into a build artifact."""

    @abstractmethod
    async def build(
        self, project: Project, code: Generation | None, timeout_seconds: float | None = None
    ) -> Build:
        """Build project code for a project and return the resulting build.

        `code` may be None for workspace-only builds (e.g. imported projects):
        the implementation then builds from the project's persistent workspace
        instead of a generation's `result_code`.

        If `timeout_seconds` is set, the build is bounded by that wall-clock budget;
        on timeout the returned Build has status FAILED (it is never raised).
        """
        ...

    @abstractmethod
    async def get_logs(self, build_id: UUID) -> list[str]:
        """Retrieve the log lines produced by a build."""
        ...
