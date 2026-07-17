"""Tests for BuildImage's optional-generation (workspace-only) build path."""

from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from garagedeployer.application.use_cases.build_image import BuildImage
from garagedeployer.domain.exceptions import GenerationNotFoundError
from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import Service, ServiceType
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


def _draft_project() -> Project:
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP))
    return project


async def test_workspace_only_build_passes_none_generation_to_pipeline() -> None:
    project = _draft_project()  # DRAFT: imported projects build straight from DRAFT
    repo = _InMemoryRepo(project)
    pipeline = AsyncMock()
    build = Build(project_id=project.id, name="demo-build", status=BuildStatus.SUCCESS)
    pipeline.build.return_value = build
    use_case = BuildImage(repo, pipeline)

    result = await use_case.execute(project.id)

    assert result.id == build.id
    pipeline.build.assert_awaited_once_with(project, None, timeout_seconds=None)
    stored = await repo.get(project.id)
    assert stored is not None
    assert stored.status == ProjectStatus.BUILDING


async def test_build_with_unknown_generation_id_still_raises() -> None:
    project = _draft_project()
    repo = _InMemoryRepo(project)
    use_case = BuildImage(repo, AsyncMock())

    with pytest.raises(GenerationNotFoundError):
        await use_case.execute(project.id, uuid4())


async def test_build_with_generation_id_passes_the_generation() -> None:
    project = _draft_project()
    generation = Generation(
        project_id=project.id,
        name="gen",
        status=GenerationStatus.COMPLETED,
        prompt="a thing",
        result_code={"main.py": "pass"},
    )
    project.generations.append(generation)
    repo = _InMemoryRepo(project)
    pipeline = AsyncMock()
    pipeline.build.return_value = Build(
        project_id=project.id, name="demo-build", status=BuildStatus.SUCCESS
    )
    use_case = BuildImage(repo, pipeline)

    await use_case.execute(project.id, generation.id)

    pipeline.build.assert_awaited_once_with(project, generation, timeout_seconds=None)
