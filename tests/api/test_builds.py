"""Tests for /api/v1/projects/{project_id}/builds routes, including the WS log stream."""

from unittest.mock import AsyncMock
from uuid import uuid4

from garagedeployer.api.dependencies import get_build_image_use_case, get_monitor_project_use_case
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import ProjectNotDeployableError, ProjectNotFoundError
from garagedeployer.domain.models.build import Build, BuildStatus


def _make_build(project_id, status: BuildStatus = BuildStatus.SUCCESS, logs=None) -> Build:
    return Build(project_id=project_id, name="demo-build", status=status, logs=logs or [])


def test_create_build_returns_201(client) -> None:
    project_id = uuid4()
    build = _make_build(project_id)
    use_case = AsyncMock()
    use_case.execute.return_value = build
    app.dependency_overrides[get_build_image_use_case] = lambda: use_case

    response = client.post(
        f"/api/v1/projects/{project_id}/builds", json={"generation_id": str(uuid4())}
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(build.id)


def test_create_build_without_generation_id_returns_201(client) -> None:
    """Workspace-only builds (imported projects) omit generation_id entirely."""
    project_id = uuid4()
    build = _make_build(project_id)
    use_case = AsyncMock()
    use_case.execute.return_value = build
    app.dependency_overrides[get_build_image_use_case] = lambda: use_case

    response = client.post(f"/api/v1/projects/{project_id}/builds", json={})

    assert response.status_code == 201
    assert response.json()["id"] == str(build.id)
    use_case.execute.assert_awaited_once_with(project_id, None)


def test_create_build_not_deployable_returns_400(client) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    use_case.execute.side_effect = ProjectNotDeployableError(
        f"Project {project_id} has no web_app service"
    )
    app.dependency_overrides[get_build_image_use_case] = lambda: use_case

    response = client.post(
        f"/api/v1/projects/{project_id}/builds", json={"generation_id": str(uuid4())}
    )

    assert response.status_code == 400


def test_get_build_returns_200(client) -> None:
    project_id = uuid4()
    build = _make_build(project_id)
    use_case = AsyncMock()
    use_case.get_build_status.return_value = build
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/builds/{build.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(build.id)


def test_get_build_returns_404_when_missing(client) -> None:
    from garagedeployer.domain.exceptions import BuildNotFoundError

    project_id = uuid4()
    build_id = uuid4()
    use_case = AsyncMock()
    use_case.get_build_status.side_effect = BuildNotFoundError(
        f"No build {build_id} found in project {project_id}"
    )
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/builds/{build_id}")

    assert response.status_code == 404


def test_stream_build_logs_sends_lines_then_completes(client) -> None:
    project_id = uuid4()
    completed_build = _make_build(
        project_id, status=BuildStatus.SUCCESS, logs=["line 1", "line 2"]
    )
    use_case = AsyncMock()
    use_case.get_build_status.return_value = completed_build
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    with client.websocket_connect(
        f"/api/v1/projects/{project_id}/builds/{completed_build.id}/logs"
    ) as websocket:
        assert websocket.receive_text() == "line 1"
        assert websocket.receive_text() == "line 2"
        complete_frame = websocket.receive_json()
        assert complete_frame == {"event": "complete", "status": "success"}


def test_list_builds_returns_all(client) -> None:
    project_id = uuid4()
    builds = [
        Build(project_id=project_id, name=f"build-{i}", status=BuildStatus.SUCCESS)
        for i in range(3)
    ]
    use_case = AsyncMock()
    use_case.list_builds.return_value = builds
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/builds")

    assert response.status_code == 200
    assert len(response.json()) == 3
    use_case.list_builds.assert_awaited_once_with(project_id)


def test_list_builds_unknown_project_returns_404(client) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    use_case.list_builds.side_effect = ProjectNotFoundError(
        f"No project found with id {project_id}"
    )
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/builds")

    assert response.status_code == 404
