"""Use case: build a project's generated code into a deployable image."""

from uuid import UUID

from garagedeployer.domain.exceptions import GenerationNotFoundError, ProjectNotFoundError
from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.project import ProjectStatus
from garagedeployer.domain.ports.build_pipeline import BuildPipeline
from garagedeployer.domain.ports.repository import ProjectRepository


class BuildImage:
    """Builds a project's generated code into a Docker image."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        build_pipeline: BuildPipeline,
        timeout_seconds: float | None = None,
    ) -> None:
        self._project_repository = project_repository
        self._build_pipeline = build_pipeline
        # "Stuck process detection" for builds is this bounded timeout, not a separate
        # watchdog: build() returns a FAILED Build on timeout, handled below.
        self._timeout_seconds = timeout_seconds

    async def execute(self, project_id: UUID, generation_id: UUID | None = None) -> Build:
        """Build a project's code and record the result.

        `generation_id=None` requests a workspace-only build (e.g. an imported
        project with no Generation); the pipeline then builds from the project's
        persistent workspace.
        """
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        generation = None
        if generation_id is not None:
            generation = next(
                (g for g in project.generations if g.id == generation_id), None
            )
            if generation is None:
                raise GenerationNotFoundError(
                    f"No generation {generation_id} found in project {project_id}"
                )

        project.mark_for_deployment()  # validate_deployable() + transition_to(BUILDING)

        build = await self._build_pipeline.build(
            project, generation, timeout_seconds=self._timeout_seconds
        )
        project.builds.append(build)
        if build.status == BuildStatus.FAILED:
            try:
                project.transition_to(ProjectStatus.FAILED)
            except Exception:
                pass  # best-effort; if already FAILED or transition invalid, ignore
        await self._project_repository.save(project)
        return build
