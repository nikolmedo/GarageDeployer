"""Tests for /api/v1/projects/{project_id}/git/* routes."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

from garagedeployer.api.dependencies import get_git_operations_use_case
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import (
    GitNotAvailableError,
    NothingToCommitError,
    ProjectNotFoundError,
    WorkspaceNotFoundError,
)
from garagedeployer.domain.models.vcs import CommitInfo, FileChange, RepoStatus


def _override(use_case: AsyncMock) -> None:
    app.dependency_overrides[get_git_operations_use_case] = lambda: use_case


def _commit_info(message: str = "initial") -> CommitInfo:
    return CommitInfo(
        sha="a" * 40,
        message=message,
        author="GarageDeployer",
        timestamp=datetime(2026, 7, 16, 12, 0, 0, tzinfo=UTC),
    )


def test_git_status_returns_contract_shape(client) -> None:
    use_case = AsyncMock()
    use_case.status.return_value = RepoStatus(
        initialized=True,
        branch="main",
        clean=False,
        changes=[FileChange(path="main.py", state="modified")],
    )
    _override(use_case)

    response = client.get(f"/api/v1/projects/{uuid4()}/git/status")

    assert response.status_code == 200
    assert response.json() == {
        "initialized": True,
        "branch": "main",
        "clean": False,
        "changes": [{"path": "main.py", "state": "modified"}],
    }


def test_git_status_uninitialized_workspace(client) -> None:
    use_case = AsyncMock()
    use_case.status.return_value = RepoStatus(initialized=False)
    _override(use_case)

    response = client.get(f"/api/v1/projects/{uuid4()}/git/status")

    assert response.status_code == 200
    body = response.json()
    assert body["initialized"] is False
    assert body["clean"] is True


def test_git_status_unknown_project_returns_404(client) -> None:
    use_case = AsyncMock()
    use_case.status.side_effect = ProjectNotFoundError("nope")
    _override(use_case)

    assert client.get(f"/api/v1/projects/{uuid4()}/git/status").status_code == 404


def test_git_status_without_git_installed_returns_503(client) -> None:
    use_case = AsyncMock()
    use_case.status.side_effect = GitNotAvailableError("git not found")
    _override(use_case)

    response = client.get(f"/api/v1/projects/{uuid4()}/git/status")

    assert response.status_code == 503
    assert "git" in response.json()["detail"].lower()


def test_git_diff_full_and_scoped(client) -> None:
    use_case = AsyncMock()
    use_case.diff.return_value = "--- a/main.py\n+++ b/main.py\n"
    _override(use_case)
    project_id = uuid4()

    full = client.get(f"/api/v1/projects/{project_id}/git/diff")
    assert full.status_code == 200
    assert full.json() == {"diff": "--- a/main.py\n+++ b/main.py\n"}
    use_case.diff.assert_awaited_with(project_id, None)

    scoped = client.get(f"/api/v1/projects/{project_id}/git/diff?path=main.py")
    assert scoped.status_code == 200
    use_case.diff.assert_awaited_with(project_id, "main.py")


def test_git_commit_returns_201_with_commit_info(client) -> None:
    use_case = AsyncMock()
    use_case.commit.return_value = _commit_info("feat: something")
    _override(use_case)
    project_id = uuid4()

    response = client.post(
        f"/api/v1/projects/{project_id}/git/commits",
        json={"message": "feat: something"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["sha"] == "a" * 40
    assert body["message"] == "feat: something"
    assert body["author"] == "GarageDeployer"
    use_case.commit.assert_awaited_once_with(project_id, "feat: something", None)


def test_git_commit_with_paths(client) -> None:
    use_case = AsyncMock()
    use_case.commit.return_value = _commit_info()
    _override(use_case)
    project_id = uuid4()

    response = client.post(
        f"/api/v1/projects/{project_id}/git/commits",
        json={"message": "partial", "paths": ["a.py", "b.py"]},
    )

    assert response.status_code == 201
    use_case.commit.assert_awaited_once_with(project_id, "partial", ["a.py", "b.py"])


def test_git_commit_nothing_to_commit_returns_400(client) -> None:
    use_case = AsyncMock()
    use_case.commit.side_effect = NothingToCommitError("clean tree")
    _override(use_case)

    response = client.post(
        f"/api/v1/projects/{uuid4()}/git/commits", json={"message": "empty"}
    )

    assert response.status_code == 400


def test_git_commit_without_workspace_returns_404(client) -> None:
    use_case = AsyncMock()
    use_case.commit.side_effect = WorkspaceNotFoundError("no workspace")
    _override(use_case)

    response = client.post(
        f"/api/v1/projects/{uuid4()}/git/commits", json={"message": "m"}
    )

    assert response.status_code == 404


def test_git_log_returns_commits_and_forwards_limit(client) -> None:
    use_case = AsyncMock()
    use_case.log.return_value = [_commit_info("second"), _commit_info("first")]
    _override(use_case)
    project_id = uuid4()

    response = client.get(f"/api/v1/projects/{project_id}/git/commits?limit=2")

    assert response.status_code == 200
    assert [c["message"] for c in response.json()] == ["second", "first"]
    use_case.log.assert_awaited_once_with(project_id, 2)
