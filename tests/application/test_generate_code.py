"""Tests for GenerateCode's generation-timeout behavior (Phase 8, Part B)."""

import asyncio
from typing import Any
from uuid import UUID

import pytest

from garagedeployer.application.use_cases.generate_code import GenerateCode
from garagedeployer.domain.exceptions import GenerationTimeoutError
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.ports.code_generator import CodeGenerator
from garagedeployer.domain.ports.repository import ProjectRepository


class _InMemoryRepo(ProjectRepository):
    def __init__(self, project: Project) -> None:
        self._store: dict[UUID, Project] = {project.id: project}

    async def save(self, project: Project) -> None:
        self._store[project.id] = project

    async def get(self, project_id: UUID) -> Project | None:
        return self._store.get(project_id)

    async def list_all(self) -> list[Project]:
        return list(self._store.values())

    async def delete(self, project_id: UUID) -> None:
        self._store.pop(project_id, None)


class _HangingGenerator(CodeGenerator):
    async def generate(self, prompt: str, context: dict[str, Any]) -> Generation:
        await asyncio.sleep(5)  # never completes within the test timeout
        raise AssertionError("generate() should have been cancelled by the timeout")

    async def iterate(self, feedback: str, current: Generation) -> Generation:
        raise NotImplementedError


async def test_generation_timeout_raises_and_marks_project_failed() -> None:
    project = Project(name="demo")
    repo = _InMemoryRepo(project)
    use_case = GenerateCode(repo, _HangingGenerator(), timeout_seconds=0.05)

    with pytest.raises(GenerationTimeoutError):
        await use_case.execute(project.id, "build me a thing")

    stored = await repo.get(project.id)
    assert stored is not None
    assert stored.status == ProjectStatus.FAILED
