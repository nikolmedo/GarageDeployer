"""Tests for deployment routes, including the WS status stream."""

from unittest.mock import AsyncMock
from uuid import uuid4

from garagedeployer.api.dependencies import (
    get_deploy_project_use_case,
    get_monitor_project_use_case,
    get_stop_deployment_use_case,
)
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import DeploymentNotFoundError
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus


def _make_deployment(project_id, status: DeploymentStatus = DeploymentStatus.RUNNING) -> Deployment:
    return Deployment(project_id=project_id, name="demo-deployment", status=status)


def test_deploy_project_returns_201(client) -> None:
    project_id = uuid4()
    deployment = _make_deployment(project_id)
    use_case = AsyncMock()
    use_case.execute.return_value = deployment
    app.dependency_overrides[get_deploy_project_use_case] = lambda: use_case

    response = client.post(f"/api/v1/projects/{project_id}/deploy")

    assert response.status_code == 201
    assert response.json()["id"] == str(deployment.id)


def test_stop_deployment_returns_200(client) -> None:
    project_id = uuid4()
    deployment = _make_deployment(project_id, status=DeploymentStatus.STOPPED)
    use_case = AsyncMock()
    use_case.execute.return_value = deployment
    app.dependency_overrides[get_stop_deployment_use_case] = lambda: use_case

    response = client.post(f"/api/v1/deployments/{deployment.id}/stop")

    assert response.status_code == 200
    assert response.json()["status"] == "stopped"


def test_get_deployment_returns_200(client) -> None:
    project_id = uuid4()
    deployment = _make_deployment(project_id)
    use_case = AsyncMock()
    use_case.get_deployment_status.return_value = deployment
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/deployments/{deployment.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(deployment.id)


def test_get_deployment_returns_404_when_missing(client) -> None:
    deployment_id = uuid4()
    use_case = AsyncMock()
    use_case.get_deployment_status.side_effect = DeploymentNotFoundError(
        f"No containers found for deployment {deployment_id}"
    )
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/deployments/{deployment_id}")

    assert response.status_code == 404


def test_stream_deployment_status_sends_frame_then_completes(client) -> None:
    project_id = uuid4()
    deployment = _make_deployment(project_id, status=DeploymentStatus.RUNNING)
    use_case = AsyncMock()
    use_case.get_deployment_status.return_value = deployment
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    with client.websocket_connect(f"/api/v1/deployments/{deployment.id}/status") as websocket:
        frame = websocket.receive_json()
        assert frame["id"] == str(deployment.id)
        assert frame["status"] == "running"


def test_list_deployments_returns_current_deployment(client) -> None:
    project_id = uuid4()
    deployment = Deployment(
        project_id=project_id, name="deploy-1", status=DeploymentStatus.RUNNING
    )
    use_case = AsyncMock()
    use_case.list_deployments.return_value = [deployment]
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/deployments")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == str(deployment.id)
    use_case.list_deployments.assert_awaited_once_with(project_id)


def test_list_deployments_without_deployment_returns_empty_list(client) -> None:
    use_case = AsyncMock()
    use_case.list_deployments.return_value = []
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{uuid4()}/deployments")

    assert response.status_code == 200
    assert response.json() == []
