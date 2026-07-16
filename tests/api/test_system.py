"""Tests for /health (root) and /api/v1/system/* routes."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from garagedeployer import __version__
from garagedeployer.api.dependencies import get_docker_client, get_monitor_project_use_case
from garagedeployer.api.main import app
from garagedeployer.infrastructure.updates.checker import UpdateCheckError, UpdateCheckResult


def test_root_health_returns_200(client) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_system_health_returns_200(client) -> None:
    response = client.get("/api/v1/system/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__


def test_system_health_includes_disk_block(client) -> None:
    response = client.get("/api/v1/system/health")

    assert response.status_code == 200
    disk = response.json()["disk"]
    assert set(disk.keys()) == {"total_bytes", "used_bytes", "percent_used", "warning"}
    assert isinstance(disk["total_bytes"], int)
    assert isinstance(disk["used_bytes"], int)
    assert isinstance(disk["percent_used"], (int, float))
    assert isinstance(disk["warning"], bool)


def test_system_resources_returns_200(client) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    use_case.get_resource_estimate.return_value = {"cpu_millicores": 500, "memory_mb": 512}
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/system/resources/{project_id}")

    assert response.status_code == 200
    assert response.json() == {"cpu_millicores": 500, "memory_mb": 512}


def test_system_update_returns_check_result(client, monkeypatch) -> None:
    async def fake_check(self) -> UpdateCheckResult:
        return UpdateCheckResult(
            current_version=__version__,
            latest_version="99.0.0",
            update_available=True,
            release_url="https://github.com/owner/repo/releases/tag/v99.0.0",
            release_notes="Changelog",
        )

    monkeypatch.setattr(
        "garagedeployer.infrastructure.updates.checker.UpdateChecker.check", fake_check
    )

    response = client.get("/api/v1/system/update")

    assert response.status_code == 200
    body = response.json()
    assert body["update_available"] is True
    assert body["latest_version"] == "99.0.0"
    assert body["current_version"] == __version__


def test_system_update_maps_check_error_to_502(client, monkeypatch) -> None:
    async def failing_check(self) -> UpdateCheckResult:
        raise UpdateCheckError("could not reach GitHub releases API")

    monkeypatch.setattr(
        "garagedeployer.infrastructure.updates.checker.UpdateChecker.check", failing_check
    )

    response = client.get("/api/v1/system/update")

    assert response.status_code == 502


def test_system_images_returns_200(client) -> None:
    image = MagicMock(id="sha256:abc", tags=["demo:latest"])
    docker_client = AsyncMock()
    docker_client.list_images.return_value = [image]
    app.dependency_overrides[get_docker_client] = lambda: docker_client

    response = client.get("/api/v1/system/images")

    assert response.status_code == 200
    assert response.json() == [{"id": "sha256:abc", "tags": ["demo:latest"]}]


def test_system_containers_returns_200(client) -> None:
    # NOTE: MagicMock(name=...) sets the mock's own repr name, not an attribute --
    # must be set afterwards via attribute assignment to mock `container.name`.
    container = MagicMock(id="container-1", status="running")
    container.name = "gd-demo"
    docker_client = AsyncMock()
    docker_client.list_containers.return_value = [container]
    app.dependency_overrides[get_docker_client] = lambda: docker_client

    response = client.get("/api/v1/system/containers")

    assert response.status_code == 200
    assert response.json() == [{"id": "container-1", "name": "gd-demo", "status": "running"}]
