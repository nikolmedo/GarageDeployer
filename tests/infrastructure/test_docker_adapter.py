"""Unit tests for DockerContainerOrchestrator.

`DockerClient` and `LocalDockerRegistry` are mocked entirely via
`MagicMock(spec=...)` -- docker-py auto-detects the async methods on the spec and
produces `AsyncMock`s for them, so `await`-ing calls just works. Real domain models
(`Project`/`Service`) are used directly since they carry no I/O.
"""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import docker.errors as docker_errors
import pytest

from garagedeployer.domain.exceptions import (
    DeploymentFailedError,
    DeploymentNotFoundError,
    NetworkCreationError,
)
from garagedeployer.domain.models.deployment import DeploymentStatus
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType
from garagedeployer.infrastructure.docker.adapter import DockerContainerOrchestrator
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.docker.registry import LocalDockerRegistry


def _make_project(*services: Service, name: str = "demo") -> Project:
    project = Project(name=name)
    for service in services:
        project.add_service(service)
    return project


def _web_service(name: str = "web") -> Service:
    return Service(name=name, type=ServiceType.WEB_APP, port_mapping={8000: 80})


def _db_service(name: str = "db", db_type: DatabaseType = DatabaseType.POSTGRESQL) -> Service:
    return Service(name=name, type=ServiceType.DATABASE, db_type=db_type)


def _sqlite_service(name: str = "db") -> Service:
    return Service(name=name, type=ServiceType.DATABASE, db_type=DatabaseType.SQLITE)


def _mock_client() -> MagicMock:
    client = MagicMock(spec=DockerClient)
    client.list_networks.return_value = []
    client.create_network.return_value = MagicMock(id="net-1")
    client.list_containers.return_value = []
    client.run_container.return_value = MagicMock(id="container-1")
    return client


def _orchestrator(
    client: MagicMock, builds_dir: Path, registry: MagicMock | None = None
) -> DockerContainerOrchestrator:
    return DockerContainerOrchestrator(client=client, registry=registry, builds_dir=builds_dir)


def _make_container(
    *,
    status: str,
    exit_code: int,
    project_id: UUID,
    deployment_name: str,
    created_at: datetime,
    service_name: str,
    container_id: str,
) -> MagicMock:
    container = MagicMock()
    container.status = status
    container.attrs = {"State": {"ExitCode": exit_code}}
    container.id = container_id
    container.labels = {
        "garagedeployer.project_id": str(project_id),
        "garagedeployer.deployment_name": deployment_name,
        "garagedeployer.deployment_created_at": created_at.isoformat(),
        "garagedeployer.service_name": service_name,
    }
    return container


async def test_create_network_creates_new_network_when_absent(tmp_path: Path) -> None:
    client = _mock_client()
    orchestrator = _orchestrator(client, tmp_path)
    project_id = uuid4()

    result = await orchestrator.create_network(project_id)

    client.list_networks.assert_awaited_once_with(
        filters={"label": f"garagedeployer.project_id={project_id}"}
    )
    client.create_network.assert_awaited_once_with(
        f"gd-net-{project_id}",
        driver="bridge",
        labels={"garagedeployer.managed": "true", "garagedeployer.project_id": str(project_id)},
    )
    assert result == "net-1"


async def test_create_network_reuses_existing_network_by_label(tmp_path: Path) -> None:
    client = _mock_client()
    existing_network = MagicMock(id="existing-net")
    client.list_networks.return_value = [existing_network]
    orchestrator = _orchestrator(client, tmp_path)

    result = await orchestrator.create_network(uuid4())

    client.create_network.assert_not_called()
    assert result == "existing-net"


async def test_create_network_wraps_error_as_network_creation_error(tmp_path: Path) -> None:
    client = _mock_client()
    client.list_networks.side_effect = docker_errors.APIError("boom")
    orchestrator = _orchestrator(client, tmp_path)

    with pytest.raises(NetworkCreationError):
        await orchestrator.create_network(uuid4())


async def test_deploy_success_returns_running_deployment_with_container_refs(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    db_container = MagicMock(id="container-db")
    web_container = MagicMock(id="container-web")
    # DATABASE/CACHE deploy before WEB_APP, so db's run_container call happens first.
    client.run_container.side_effect = [db_container, web_container]

    registry = MagicMock(spec=LocalDockerRegistry)
    registry.repository_for.side_effect = (
        lambda project_id, service_name: f"localhost:5000/{project_id}/{service_name}"
    )

    orchestrator = _orchestrator(client, tmp_path, registry=registry)
    project = _make_project(_db_service(), _web_service())

    deployment = await orchestrator.deploy(project)

    assert deployment.status == DeploymentStatus.RUNNING
    assert deployment.project_id == project.id
    assert deployment.container_refs == {"db": "container-db", "web": "container-web"}


async def test_deploy_skips_sqlite_service_no_container(tmp_path: Path) -> None:
    client = _mock_client()
    orchestrator = _orchestrator(client, tmp_path)
    project = _make_project(_sqlite_service(), _web_service())

    deployment = await orchestrator.deploy(project)

    assert client.run_container.await_count == 1
    assert set(deployment.container_refs.keys()) == {"web"}


async def test_deploy_removes_stale_container_before_recreating(tmp_path: Path) -> None:
    client = _mock_client()
    stale_container = MagicMock(id="stale-1")
    client.list_containers.return_value = [stale_container]
    orchestrator = _orchestrator(client, tmp_path)
    project = _make_project(_web_service())

    await orchestrator.deploy(project)

    client.remove_container.assert_any_await(stale_container, force=True)


async def test_deploy_failure_raises_deployment_failed_error_wrapping_cause(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    client.run_container.side_effect = docker_errors.APIError("boom")
    orchestrator = _orchestrator(client, tmp_path)
    project = _make_project(_web_service())

    with pytest.raises(DeploymentFailedError) as exc_info:
        await orchestrator.deploy(project)

    assert exc_info.value.__cause__ is not None


async def test_stop_stops_all_containers_without_removing_them(tmp_path: Path) -> None:
    client = _mock_client()
    c1, c2 = MagicMock(), MagicMock()
    client.list_containers.return_value = [c1, c2]
    orchestrator = _orchestrator(client, tmp_path)

    await orchestrator.stop(uuid4())

    client.stop_container.assert_any_await(c1)
    client.stop_container.assert_any_await(c2)
    client.remove_container.assert_not_called()


async def test_stop_raises_deployment_not_found_when_no_containers(tmp_path: Path) -> None:
    client = _mock_client()
    orchestrator = _orchestrator(client, tmp_path)

    with pytest.raises(DeploymentNotFoundError):
        await orchestrator.stop(uuid4())


async def test_get_status_returns_running_when_all_containers_running(tmp_path: Path) -> None:
    client = _mock_client()
    project_id = uuid4()
    created_at = datetime.now(UTC)
    c1 = _make_container(
        status="running",
        exit_code=0,
        project_id=project_id,
        deployment_name="demo-deployment",
        created_at=created_at,
        service_name="web",
        container_id="c1",
    )
    c2 = _make_container(
        status="running",
        exit_code=0,
        project_id=project_id,
        deployment_name="demo-deployment",
        created_at=created_at,
        service_name="db",
        container_id="c2",
    )
    client.list_containers.return_value = [c1, c2]
    orchestrator = _orchestrator(client, tmp_path)

    deployment = await orchestrator.get_status(uuid4())

    assert deployment.status == DeploymentStatus.RUNNING
    assert deployment.project_id == project_id
    assert deployment.container_refs == {"web": "c1", "db": "c2"}
    client.reload_container.assert_any_await(c1)
    client.reload_container.assert_any_await(c2)


async def test_get_status_returns_stopped_when_all_containers_exited_zero(tmp_path: Path) -> None:
    client = _mock_client()
    project_id = uuid4()
    created_at = datetime.now(UTC)
    c1 = _make_container(
        status="exited",
        exit_code=0,
        project_id=project_id,
        deployment_name="demo-deployment",
        created_at=created_at,
        service_name="web",
        container_id="c1",
    )
    client.list_containers.return_value = [c1]
    orchestrator = _orchestrator(client, tmp_path)

    deployment = await orchestrator.get_status(uuid4())

    assert deployment.status == DeploymentStatus.STOPPED


async def test_get_status_returns_failed_when_any_container_exited_nonzero(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    project_id = uuid4()
    created_at = datetime.now(UTC)
    running = _make_container(
        status="running",
        exit_code=0,
        project_id=project_id,
        deployment_name="demo-deployment",
        created_at=created_at,
        service_name="web",
        container_id="c1",
    )
    crashed = _make_container(
        status="exited",
        exit_code=1,
        project_id=project_id,
        deployment_name="demo-deployment",
        created_at=created_at,
        service_name="worker",
        container_id="c2",
    )
    client.list_containers.return_value = [running, crashed]
    orchestrator = _orchestrator(client, tmp_path)

    deployment = await orchestrator.get_status(uuid4())

    assert deployment.status == DeploymentStatus.FAILED


async def test_get_status_raises_deployment_not_found_when_no_containers(tmp_path: Path) -> None:
    client = _mock_client()
    orchestrator = _orchestrator(client, tmp_path)

    with pytest.raises(DeploymentNotFoundError):
        await orchestrator.get_status(uuid4())


async def test_deploy_applies_memory_and_cpu_limits_when_set(tmp_path: Path) -> None:
    client = _mock_client()
    orchestrator = DockerContainerOrchestrator(
        client=client, registry=None, builds_dir=tmp_path, memory_limit="256m", cpu_limit=1.5
    )
    project = _make_project(_web_service())

    await orchestrator.deploy(project)

    _, kwargs = client.run_container.await_args
    assert kwargs["mem_limit"] == "256m"
    assert kwargs["nano_cpus"] == int(1.5 * 1_000_000_000)


async def test_deploy_omits_resource_limits_when_unset(tmp_path: Path) -> None:
    client = _mock_client()
    orchestrator = _orchestrator(client, tmp_path)  # no limits
    project = _make_project(_web_service())

    await orchestrator.deploy(project)

    _, kwargs = client.run_container.await_args
    assert "mem_limit" not in kwargs
    assert "nano_cpus" not in kwargs


# --- teardown_project ----------------------------------------------------------------


async def test_teardown_project_removes_labeled_containers_then_networks(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    container_a, container_b = MagicMock(), MagicMock()
    network = MagicMock()
    client.list_containers.return_value = [container_a, container_b]
    client.list_networks.return_value = [network]
    orchestrator = _orchestrator(client, tmp_path)
    project_id = uuid4()

    await orchestrator.teardown_project(project_id)

    client.list_containers.assert_awaited_once_with(
        filters={"label": f"garagedeployer.project_id={project_id}"}, all=True
    )
    client.remove_container.assert_any_await(container_a, force=True)
    client.remove_container.assert_any_await(container_b, force=True)
    client.list_networks.assert_awaited_once_with(
        filters={"label": f"garagedeployer.project_id={project_id}"}
    )
    client.remove_network.assert_awaited_once_with(network)


async def test_teardown_project_is_a_noop_when_nothing_matches(tmp_path: Path) -> None:
    client = _mock_client()  # list_containers/list_networks already return []
    orchestrator = _orchestrator(client, tmp_path)

    await orchestrator.teardown_project(uuid4())

    client.remove_container.assert_not_called()
    client.remove_network.assert_not_called()


async def test_teardown_project_swallows_not_found_on_already_removed_resources(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    client.list_containers.return_value = [MagicMock()]
    client.list_networks.return_value = [MagicMock()]
    client.remove_container.side_effect = docker_errors.NotFound("gone")
    client.remove_network.side_effect = docker_errors.NotFound("gone")
    orchestrator = _orchestrator(client, tmp_path)

    await orchestrator.teardown_project(uuid4())  # must not raise
