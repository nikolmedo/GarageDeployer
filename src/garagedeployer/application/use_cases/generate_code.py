"""Use case: generate and iterate on a project's code via an LLM."""

import asyncio
from typing import Any
from uuid import UUID

from garagedeployer.domain.exceptions import (
    GenerationNotFoundError,
    GenerationTimeoutError,
    ProjectNotFoundError,
)
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import ProjectStatus
from garagedeployer.domain.ports.code_generator import CodeGenerator
from garagedeployer.domain.ports.repository import ProjectRepository


class GenerateCode:
    """Generates new code for a project, or iterates on an existing generation."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        code_generator: CodeGenerator,
        timeout_seconds: float | None = None,
    ) -> None:
        self._project_repository = project_repository
        self._code_generator = code_generator
        # "Stuck process detection" for generation is this bounded timeout, not a
        # separate watchdog: asyncio.wait_for aborts a hung LLM call below.
        self._timeout_seconds = timeout_seconds

    async def execute(
        self, project_id: UUID, prompt: str, context: dict[str, Any] | None = None
    ) -> Generation:
        """Generate code for a project from a natural-language prompt."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        merged_context = {**(context or {}), "project_id": project.id}
        if project.status == ProjectStatus.DRAFT:
            project.transition_to(ProjectStatus.GENERATING)

        try:
            if self._timeout_seconds is not None:
                generation = await asyncio.wait_for(
                    self._code_generator.generate(prompt, merged_context),
                    timeout=self._timeout_seconds,
                )
            else:
                generation = await self._code_generator.generate(prompt, merged_context)
            project.generations.append(generation)
            await self._project_repository.save(project)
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

    async def iterate(self, project_id: UUID, generation_id: UUID, feedback: str) -> Generation:
        """Refine an existing generation based on user feedback."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        current = next((g for g in project.generations if g.id == generation_id), None)
        if current is None:
            raise GenerationNotFoundError(
                f"No generation {generation_id} found in project {project_id}"
            )

        updated = await self._code_generator.iterate(feedback, current)
        project.generations = [
            updated if g.id == generation_id else g for g in project.generations
        ]
        await self._project_repository.save(project)
        return updated
