"""Tests for /api/v1/projects routes."""

from unittest.mock import AsyncMock
from uuid import uuid4

from garagedeployer.api.dependencies import (
    get_create_project_use_case,
    get_delete_project_use_case,
    get_get_project_use_case,
    get_import_project_use_case,
    get_list_projects_use_case,
)
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import (
    GitCommandError,
    GitNotAvailableError,
    InvalidGitUrlError,
    ProjectNotFoundError,
)
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import Service, ServiceType


def _make_project(name: str = "demo") -> Project:
    return Project(
        name=name,
        status=ProjectStatus.DRAFT,
        services=[Service(name="web", type=ServiceType.WEB_APP)],
    )


# --- POST /projects/import -----------------------------------------------------------


def test_import_project_returns_201(client) -> None:
    project = _make_project("imported")
    use_case = AsyncMock()
    use_case.execute.return_value = project
    app.dependency_overrides[get_import_project_use_case] = lambda: use_case

    response = client.post(
        "/api/v1/projects/import",
        json={"name": "imported", "git_url": "https://github.com/acme/demo.git"},
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(project.id)
    use_case.execute.assert_awaited_once_with(
        "imported", "https://github.com/acme/demo.git"
    )


def test_import_project_invalid_url_returns_400(client) -> None:
    use_case = AsyncMock()
    use_case.execute.side_effect = InvalidGitUrlError("only https:// supported")
    app.dependency_overrides[get_import_project_use_case] = lambda: use_case

    response = client.post(
        "/api/v1/projects/import",
        json={"name": "imported", "git_url": "file:///etc/passwd"},
    )

    assert response.status_code == 400


def test_import_project_clone_failure_returns_503(client) -> None:
    use_case = AsyncMock()
    use_case.execute.side_effect = GitCommandError("clone failed")
    app.dependency_overrides[get_import_project_use_case] = lambda: use_case

    response = client.post(
        "/api/v1/projects/import",
        json={"name": "imported", "git_url": "https://example.com/repo.git"},
    )

    assert response.status_code == 503


def test_import_project_without_git_installed_returns_503(client) -> None:
    use_case = AsyncMock()
    use_case.execute.side_effect = GitNotAvailableError("git not found")
    app.dependency_overrides[get_import_project_use_case] = lambda: use_case

    response = client.post(
        "/api/v1/projects/import",
        json={"name": "imported", "git_url": "https://example.com/repo.git"},
    )

    assert response.status_code == 503


def test_create_project_returns_201(client) -> None:
    project = _make_project()
    use_case = AsyncMock()
    use_case.execute.return_value = project
    app.dependency_overrides[get_create_project_use_case] = lambda: use_case

    response = client.post(
        "/api/v1/projects",
        json={"name": "demo", "services": [{"name": "web", "type": "web_app"}]},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == str(project.id)
    assert body["name"] == "demo"
    assert len(body["services"]) == 1
    use_case.execute.assert_awaited_once()


def test_list_projects_returns_200(client) -> None:
    projects = [_make_project("one"), _make_project("two")]
    use_case = AsyncMock()
    use_case.execute.return_value = projects
    app.dependency_overrides[get_list_projects_use_case] = lambda: use_case

    response = client.get("/api/v1/projects")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_get_project_returns_200(client) -> None:
    project = _make_project()
    use_case = AsyncMock()
    use_case.execute.return_value = project
    app.dependency_overrides[get_get_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(project.id)


def test_get_project_returns_404_when_missing(client) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    use_case.execute.side_effect = ProjectNotFoundError(f"No project found with id {project_id}")
    app.dependency_overrides[get_get_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}")

    assert response.status_code == 404


def test_delete_project_returns_204_then_404_on_second_delete(client) -> None:
    project = _make_project()
    get_use_case = AsyncMock()
    delete_use_case = AsyncMock()
    get_use_case.execute.return_value = project
    app.dependency_overrides[get_get_project_use_case] = lambda: get_use_case
    app.dependency_overrides[get_delete_project_use_case] = lambda: delete_use_case

    first = client.delete(f"/api/v1/projects/{project.id}")
    assert first.status_code == 204
    delete_use_case.execute.assert_awaited_once_with(project.id)

    # Simulate the project no longer existing for the second delete attempt.
    get_use_case.execute.side_effect = ProjectNotFoundError(
        f"No project found with id {project.id}"
    )
    second = client.delete(f"/api/v1/projects/{project.id}")
    assert second.status_code == 404
