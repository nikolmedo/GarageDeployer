"""Tests for ImportProject: URL validation, clone success, and failure cleanup."""

from pathlib import Path
from uuid import UUID

import pytest

from garagedeployer.application.use_cases.import_project import ImportProject
from garagedeployer.domain.exceptions import GitCommandError, InvalidGitUrlError
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import ServiceType
from garagedeployer.domain.models.vcs import CommitInfo, RepoStatus
from garagedeployer.domain.models.workspace import FileEntry
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.version_control import VersionControl
from garagedeployer.domain.ports.workspace import Workspace


class _InMemoryRepo(ProjectRepository):
    def __init__(self) -> None:
        self._store: dict[UUID, Project] = {}

    async def save(self, project: Project) -> None:
        self._store[project.id] = project

    async def get(self, project_id: UUID) -> Project | None:
        return self._store.get(project_id)

    async def list_all(self) -> list[Project]:
        return list(self._store.values())

    async def delete(self, project_id: UUID) -> None:
        self._store.pop(project_id, None)


class _FakeWorkspace(Workspace):
    def __init__(self) -> None:
        self.removed: list[UUID] = []

    def root(self, project_id: UUID) -> Path:
        return Path("fake") / str(project_id)

    async def exists(self, project_id: UUID) -> bool:
        return False

    async def materialize(self, project_id: UUID, files: dict[str, str]) -> None:
        pass

    async def list_files(self, project_id: UUID) -> list[FileEntry]:
        return []

    async def read_file(self, project_id: UUID, path: str) -> str:
        raise FileNotFoundError(path)

    async def write_file(self, project_id: UUID, path: str, content: str) -> None:
        pass

    async def delete_file(self, project_id: UUID, path: str) -> None:
        pass

    async def remove(self, project_id: UUID) -> None:
        self.removed.append(project_id)


class _FakeVcs(VersionControl):
    def __init__(self, clone_error: Exception | None = None) -> None:
        self.cloned: list[tuple[str, Path, int | None]] = []
        self._clone_error = clone_error

    async def is_repo(self, path: Path) -> bool:
        return False

    async def init(self, path: Path) -> None:
        pass

    async def status(self, path: Path) -> RepoStatus:
        return RepoStatus(initialized=False)

    async def diff(self, path: Path, file_path: str | None = None) -> str:
        return ""

    async def commit(
        self, path: Path, message: str, paths: list[str] | None = None
    ) -> CommitInfo:
        raise NotImplementedError

    async def log(self, path: Path, limit: int = 50) -> list[CommitInfo]:
        return []

    async def clone(self, url: str, dest: Path, depth: int | None = None) -> None:
        if self._clone_error is not None:
            raise self._clone_error
        self.cloned.append((url, dest, depth))


async def test_import_clones_shallow_and_saves_project_without_generation() -> None:
    repo = _InMemoryRepo()
    workspace = _FakeWorkspace()
    vcs = _FakeVcs()
    use_case = ImportProject(repo, workspace, vcs)

    project = await use_case.execute("demo", "https://github.com/acme/demo.git")

    assert project.status == ProjectStatus.DRAFT
    assert project.generations == []
    assert [s.type for s in project.services] == [ServiceType.WEB_APP]
    assert vcs.cloned == [
        ("https://github.com/acme/demo.git", workspace.root(project.id), 1)
    ]
    assert await repo.get(project.id) is not None


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "/home/user/repo",
        "C:\\repos\\demo",
        "--upload-pack=evil",
        "-oProxyCommand=evil",
        "git@github.com:acme/demo.git",
        "http://github.com/acme/demo.git",
        "",
    ],
)
async def test_import_rejects_non_https_urls(bad_url: str) -> None:
    use_case = ImportProject(_InMemoryRepo(), _FakeWorkspace(), _FakeVcs())

    with pytest.raises(InvalidGitUrlError):
        await use_case.execute("demo", bad_url)


async def test_import_clone_failure_cleans_workspace_and_saves_nothing() -> None:
    repo = _InMemoryRepo()
    workspace = _FakeWorkspace()
    vcs = _FakeVcs(clone_error=GitCommandError("clone failed"))
    use_case = ImportProject(repo, workspace, vcs)

    with pytest.raises(GitCommandError):
        await use_case.execute("demo", "https://github.com/acme/demo.git")

    assert len(workspace.removed) == 1
    assert await repo.list_all() == []
