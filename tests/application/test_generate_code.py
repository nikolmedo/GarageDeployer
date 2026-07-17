"""Tests for GenerateCode: timeout behavior (Phase 8) and workspace/git sync (D3)."""

import asyncio
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from garagedeployer.application.use_cases.generate_code import GenerateCode
from garagedeployer.domain.exceptions import GenerationTimeoutError
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.vcs import CommitInfo, RepoStatus
from garagedeployer.domain.models.workspace import FileEntry
from garagedeployer.domain.ports.code_generator import CodeGenerator, OnFileCallback
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.version_control import VersionControl
from garagedeployer.domain.ports.workspace import Workspace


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
    async def generate(
        self,
        prompt: str,
        context: dict[str, Any],
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        await asyncio.sleep(5)  # never completes within the test timeout
        raise AssertionError("generate() should have been cancelled by the timeout")

    async def iterate(
        self,
        feedback: str,
        current: Generation,
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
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


# --- Phase 5a: pre-allocated generation ids + D3 workspace/git sync ------------------


class _StubGenerator(CodeGenerator):
    def __init__(self, result_code: dict[str, str]) -> None:
        self._result_code = result_code

    async def generate(
        self,
        prompt: str,
        context: dict[str, Any],
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        if on_file is not None:
            for path, content in self._result_code.items():
                on_file(path, content)
        return Generation(
            project_id=context["project_id"],
            name="gen",
            status=GenerationStatus.COMPLETED,
            prompt=prompt,
            result_code=dict(self._result_code),
        )

    async def iterate(
        self,
        feedback: str,
        current: Generation,
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        current.record_feedback(feedback)
        return current


class _RecordingWorkspace(Workspace):
    """In-memory Workspace fake that records calls into a shared event list."""

    def __init__(self, events: list[str], fail_materialize: bool = False) -> None:
        self.events = events
        self._fail_materialize = fail_materialize
        self.files: dict[str, str] = {}

    def root(self, project_id: UUID) -> Path:
        return Path("fake") / str(project_id)

    async def exists(self, project_id: UUID) -> bool:
        return True

    async def materialize(self, project_id: UUID, files: dict[str, str]) -> None:
        if self._fail_materialize:
            raise OSError("disk full")
        self.events.append("materialize")
        self.files.update(files)

    async def list_files(self, project_id: UUID) -> list[FileEntry]:
        return [FileEntry(path=p, size=len(c)) for p, c in self.files.items()]

    async def read_file(self, project_id: UUID, path: str) -> str:
        return self.files[path]

    async def write_file(self, project_id: UUID, path: str, content: str) -> None:
        self.files[path] = content

    async def delete_file(self, project_id: UUID, path: str) -> None:
        del self.files[path]

    async def remove(self, project_id: UUID) -> None:
        self.files.clear()


class _RecordingVcs(VersionControl):
    """In-memory VersionControl fake recording commits into a shared event list."""

    def __init__(self, events: list[str], is_repo: bool = True, dirty: bool = False) -> None:
        self.events = events
        self._is_repo = is_repo
        self._dirty = dirty

    async def is_repo(self, path: Path) -> bool:
        return self._is_repo

    async def init(self, path: Path) -> None:
        self.events.append("init")
        self._is_repo = True

    async def status(self, path: Path) -> RepoStatus:
        return RepoStatus(initialized=self._is_repo, branch="main", clean=not self._dirty)

    async def diff(self, path: Path, file_path: str | None = None) -> str:
        return ""

    async def commit(
        self, path: Path, message: str, paths: list[str] | None = None
    ) -> CommitInfo:
        self.events.append(f"commit: {message}")
        self._dirty = False
        from datetime import UTC, datetime

        return CommitInfo(
            sha="a" * 40, message=message, author="GarageDeployer", timestamp=datetime.now(UTC)
        )

    async def log(self, path: Path, limit: int = 50) -> list[CommitInfo]:
        return []

    async def clone(self, url: str, dest: Path, depth: int | None = None) -> None:
        self.events.append(f"clone: {url}")


async def test_execute_uses_preallocated_generation_id() -> None:
    project = Project(name="demo")
    repo = _InMemoryRepo(project)
    use_case = GenerateCode(repo, _StubGenerator({"main.py": "pass"}))
    preallocated = uuid4()

    generation = await use_case.execute(project.id, "a thing", generation_id=preallocated)

    assert generation.id == preallocated
    stored = await repo.get(project.id)
    assert stored is not None
    assert stored.generations[0].id == preallocated


async def test_d3_sync_commits_wip_then_materializes_then_commits_generation() -> None:
    project = Project(name="demo")
    repo = _InMemoryRepo(project)
    events: list[str] = []
    workspace = _RecordingWorkspace(events)
    vcs = _RecordingVcs(events, is_repo=True, dirty=True)
    use_case = GenerateCode(
        repo, _StubGenerator({"main.py": "pass"}), workspace=workspace, version_control=vcs
    )

    generation = await use_case.execute(project.id, "build me a todo app with extras")

    assert events[0] == "commit: WIP before generation"
    assert events[1] == "materialize"
    expected = f"commit: Generation {str(generation.id)[:8]}: {generation.prompt[:50]}"
    assert events[2] == expected
    assert workspace.files == {"main.py": "pass"}


async def test_d3_sync_initializes_repo_when_missing_and_skips_wip_commit() -> None:
    project = Project(name="demo")
    repo = _InMemoryRepo(project)
    events: list[str] = []
    workspace = _RecordingWorkspace(events)
    vcs = _RecordingVcs(events, is_repo=False)
    use_case = GenerateCode(
        repo, _StubGenerator({"main.py": "pass"}), workspace=workspace, version_control=vcs
    )

    await use_case.execute(project.id, "a thing")

    assert events[0] == "materialize"
    assert events[1] == "init"
    assert events[2].startswith("commit: Generation ")


async def test_execute_forwards_on_file_callback_to_the_generator() -> None:
    project = Project(name="demo")
    repo = _InMemoryRepo(project)
    use_case = GenerateCode(repo, _StubGenerator({"main.py": "pass", "app.py": "x = 1"}))
    previews: list[tuple[str, str]] = []

    await use_case.execute(
        project.id, "a thing", on_file=lambda path, content: previews.append((path, content))
    )

    assert previews == [("main.py", "pass"), ("app.py", "x = 1")]


async def test_workspace_sync_failure_never_fails_the_generation() -> None:
    project = Project(name="demo")
    repo = _InMemoryRepo(project)
    events: list[str] = []
    workspace = _RecordingWorkspace(events, fail_materialize=True)
    vcs = _RecordingVcs(events)
    use_case = GenerateCode(
        repo, _StubGenerator({"main.py": "pass"}), workspace=workspace, version_control=vcs
    )

    generation = await use_case.execute(project.id, "a thing")

    assert generation.result_code == {"main.py": "pass"}
    stored = await repo.get(project.id)
    assert stored is not None
    assert stored.status == ProjectStatus.GENERATING  # not FAILED
    assert len(stored.generations) == 1
