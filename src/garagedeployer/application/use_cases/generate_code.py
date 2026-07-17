"""Use case: generate and iterate on a project's code via an LLM."""

import asyncio
import logging
from typing import Any
from uuid import UUID

from garagedeployer.domain.exceptions import (
    GenerationNotFoundError,
    GenerationTimeoutError,
    NothingToCommitError,
    ProjectNotFoundError,
)
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import ProjectStatus
from garagedeployer.domain.ports.code_generator import CodeGenerator, OnFileCallback
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.version_control import VersionControl
from garagedeployer.domain.ports.workspace import Workspace

logger = logging.getLogger(__name__)

_PROMPT_EXCERPT_CHARS = 50


class GenerateCode:
    """Generates new code for a project, or iterates on an existing generation."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        code_generator: CodeGenerator,
        timeout_seconds: float | None = None,
        workspace: Workspace | None = None,
        version_control: VersionControl | None = None,
    ) -> None:
        self._project_repository = project_repository
        self._code_generator = code_generator
        # "Stuck process detection" for generation is this bounded timeout, not a
        # separate watchdog: asyncio.wait_for aborts a hung LLM call below.
        self._timeout_seconds = timeout_seconds
        # Both optional: workspace materialization and git sync are best-effort
        # conveniences layered on top of generation, never a reason to fail it.
        self._workspace = workspace
        self._version_control = version_control

    async def execute(
        self,
        project_id: UUID,
        prompt: str,
        context: dict[str, Any] | None = None,
        generation_id: UUID | None = None,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        """Generate code for a project from a natural-language prompt.

        `generation_id`, when given, becomes the id of the resulting Generation --
        this lets callers (the background-generation route) pre-allocate the id
        and hand it to clients before the generation completes.

        `on_file`, when given, is forwarded to the code generator, which invokes
        it with (path, content) previews while the generation is still running.
        """
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        merged_context = {**(context or {}), "project_id": project.id}
        if project.status == ProjectStatus.DRAFT:
            project.transition_to(ProjectStatus.GENERATING)

        try:
            if self._timeout_seconds is not None:
                generation = await asyncio.wait_for(
                    self._code_generator.generate(prompt, merged_context, on_file=on_file),
                    timeout=self._timeout_seconds,
                )
            else:
                generation = await self._code_generator.generate(
                    prompt, merged_context, on_file=on_file
                )
            if generation_id is not None:
                generation.id = generation_id
            project.generations.append(generation)
            await self._project_repository.save(project)
            await self._sync_workspace(project_id, generation)
            return generation
        except TimeoutError as exc:
            try:
                project.transition_to(ProjectStatus.FAILED)
            except Exception:
                pass  # best-effort; if already FAILED or transition invalid, ignore
            await self._project_repository.save(project)
            raise GenerationTimeoutError(
                f"Generation timed out after {self._timeout_seconds}s"
            ) from exc
        except Exception:
            try:
                project.transition_to(ProjectStatus.FAILED)
            except Exception:
                pass  # best-effort; if already FAILED or transition invalid, ignore
            await self._project_repository.save(project)
            raise

    async def iterate(
        self,
        project_id: UUID,
        generation_id: UUID,
        feedback: str,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        """Refine an existing generation based on user feedback."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        current = next((g for g in project.generations if g.id == generation_id), None)
        if current is None:
            raise GenerationNotFoundError(
                f"No generation {generation_id} found in project {project_id}"
            )

        updated = await self._code_generator.iterate(feedback, current, on_file=on_file)
        project.generations = [
            updated if g.id == generation_id else g for g in project.generations
        ]
        await self._project_repository.save(project)
        await self._sync_workspace(project_id, updated)
        return updated

    async def _sync_workspace(self, project_id: UUID, generation: Generation) -> None:
        """Materialize the generation into the workspace and commit it (D3 rule).

        Ordering: (1) auto-commit a dirty workspace as "WIP before generation" so
        user edits are never silently destroyed, (2) materialize `result_code`,
        (3) commit the generation. Everything here is best-effort -- failures are
        logged and never propagate, because the generation itself already
        succeeded and was persisted.
        """
        if self._workspace is None:
            return
        try:
            root = self._workspace.root(project_id)
            vcs = self._version_control

            if vcs is not None and await vcs.is_repo(root):
                status = await vcs.status(root)
                if not status.clean:
                    await vcs.commit(root, "WIP before generation")

            await self._workspace.materialize(project_id, generation.result_code)

            if vcs is not None:
                if not await vcs.is_repo(root):
                    await vcs.init(root)
                excerpt = generation.prompt[:_PROMPT_EXCERPT_CHARS]
                try:
                    await vcs.commit(
                        root, f"Generation {str(generation.id)[:8]}: {excerpt}"
                    )
                except NothingToCommitError:
                    pass  # regeneration produced identical content -- fine
        except Exception:
            logger.exception(
                "Best-effort workspace sync failed for project %s (generation %s)",
                project_id,
                generation.id,
            )
