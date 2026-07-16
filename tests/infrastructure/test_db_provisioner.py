"""Unit tests for DockerDatabaseProvisioner.

`DockerClient` is mocked entirely via `MagicMock(spec=DockerClient)` -- docker-py
auto-detects the async methods on the spec and produces `AsyncMock`s for them, so
`await`-ing calls just works. `DockerSecretManager` is used for real against
`tmp_path`, which is simpler than mocking secret storage and exercises real
encryption end to end.
"""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from garagedeployer.domain.exceptions import (
    DatabaseHealthCheckError,
    DatabaseNotFoundError,
    SecretNotFoundError,
    UnsupportedDatabaseTypeError,
)
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType
from garagedeployer.infrastructure.database.provisioner import DockerDatabaseProvisioner
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.docker.image_resolution import DB_BASE_IMAGES
from garagedeployer.infrastructure.secrets.manager import DockerSecretManager, derive_fernet_key


def _secret_manager(tmp_path: Path) -> DockerSecretManager:
    return DockerSecretManager(
        derive_fernet_key("test-secret"), storage_path=tmp_path / "secrets.enc.json"
    )


def _mock_client() -> MagicMock:
    client = MagicMock(spec=DockerClient)
    client.list_networks.return_value = []
    client.create_network.return_value = MagicMock(id="net-1")
    client.list_containers.return_value = []
    client.run_container.return_value = MagicMock()
    client.exec_run.return_value = MagicMock(exit_code=0, output=b"")
    return client


def _provisioner(
    client: MagicMock, tmp_path: Path, *, retries: int = 3, delay: float = 0.0
) -> DockerDatabaseProvisioner:
    return DockerDatabaseProvisioner(
        _secret_manager(tmp_path),
        client=client,
        databases_dir=tmp_path / "databases",
        health_check_retries=retries,
        health_check_delay_seconds=delay,
    )


async def test_provision_postgresql_creates_container_with_correct_image_and_env(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    provisioner = _provisioner(client, tmp_path)
    project_id = uuid4()

    service = await provisioner.provision("postgresql", project_id)

    client.run_container.assert_awaited_once()
    args, kwargs = client.run_container.await_args
    assert args[0] == DB_BASE_IMAGES[DatabaseType.POSTGRESQL]
    assert kwargs["name"] == f"gd-{project_id}-db-postgresql"
    assert kwargs["network"] == f"gd-net-{project_id}"
    assert kwargs["environment"]["POSTGRES_USER"] == "garagedeployer"
    assert kwargs["environment"]["POSTGRES_DB"] == "garagedeployer"
    assert "POSTGRES_PASSWORD" in kwargs["environment"]
    assert service.type == ServiceType.DATABASE
    assert service.db_type == DatabaseType.POSTGRESQL


async def test_provision_mysql_creates_container_with_correct_image_and_env(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    provisioner = _provisioner(client, tmp_path)
    project_id = uuid4()

    service = await provisioner.provision("mysql", project_id)

    _, kwargs = client.run_container.await_args
    assert client.run_container.await_args.args[0] == DB_BASE_IMAGES[DatabaseType.MYSQL]
    assert kwargs["environment"]["MYSQL_DATABASE"] == "garagedeployer"
    assert "MYSQL_ROOT_PASSWORD" in kwargs["environment"]
    assert service.db_type == DatabaseType.MYSQL


async def test_provision_redis_creates_container_with_password_command(tmp_path: Path) -> None:
    client = _mock_client()
    client.exec_run.return_value = MagicMock(exit_code=0, output=b"PONG")
    provisioner = _provisioner(client, tmp_path)
    project_id = uuid4()

    service = await provisioner.provision("redis", project_id)

    _, kwargs = client.run_container.await_args
    assert client.run_container.await_args.args[0] == DB_BASE_IMAGES[DatabaseType.REDIS]
    assert kwargs["environment"] == {}
    assert kwargs["command"][:2] == ["redis-server", "--requirepass"]
    assert isinstance(kwargs["command"][2], str) and kwargs["command"][2]
    assert service.db_type == DatabaseType.REDIS


async def test_provision_mongodb_creates_container_with_correct_image_and_env(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    client.exec_run.return_value = MagicMock(exit_code=0, output=b"1")
    provisioner = _provisioner(client, tmp_path)
    project_id = uuid4()

    service = await provisioner.provision("mongodb", project_id)

    _, kwargs = client.run_container.await_args
    assert client.run_container.await_args.args[0] == DB_BASE_IMAGES[DatabaseType.MONGODB]
    assert kwargs["environment"]["MONGO_INITDB_ROOT_USERNAME"] == "garagedeployer"
    assert "MONGO_INITDB_ROOT_PASSWORD" in kwargs["environment"]
    assert service.db_type == DatabaseType.MONGODB


async def test_provision_sqlite_creates_file_without_container(tmp_path: Path) -> None:
    client = _mock_client()
    provisioner = _provisioner(client, tmp_path)
    project_id = uuid4()

    service = await provisioner.provision("sqlite", project_id)

    client.run_container.assert_not_called()
    assert service.db_type == DatabaseType.SQLITE
    db_path = tmp_path / "databases" / "sqlite" / f"{service.id}.sqlite3"
    assert db_path.exists()
    assert service.env_vars["DATABASE_URL"] == f"sqlite:///{db_path.as_posix()}"


async def test_provision_unsupported_db_type_raises_error(tmp_path: Path) -> None:
    client = _mock_client()
    provisioner = _provisioner(client, tmp_path)

    with pytest.raises(UnsupportedDatabaseTypeError):
        await provisioner.provision("oracle", uuid4())

    client.run_container.assert_not_called()


async def test_provision_health_check_retries_then_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _mock_client()
    client.exec_run.side_effect = [
        MagicMock(exit_code=1, output=b""),
        MagicMock(exit_code=1, output=b""),
        MagicMock(exit_code=0, output=b""),
    ]
    sleep_mock = AsyncMock()
    monkeypatch.setattr(
        "garagedeployer.infrastructure.database.provisioner.asyncio.sleep", sleep_mock
    )
    provisioner = _provisioner(client, tmp_path, retries=5, delay=0.01)

    service = await provisioner.provision("postgresql", uuid4())

    assert client.exec_run.await_count == 3
    assert sleep_mock.await_count == 2
    assert service.db_type == DatabaseType.POSTGRESQL


async def test_provision_health_check_exhausted_raises_database_health_check_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _mock_client()
    client.exec_run.return_value = MagicMock(exit_code=1, output=b"")
    monkeypatch.setattr(
        "garagedeployer.infrastructure.database.provisioner.asyncio.sleep", AsyncMock()
    )
    provisioner = _provisioner(client, tmp_path, retries=2, delay=0.01)

    with pytest.raises(DatabaseHealthCheckError):
        await provisioner.provision("postgresql", uuid4())


async def test_provision_is_idempotent_when_container_already_running(tmp_path: Path) -> None:
    project_id = uuid4()
    service_id = uuid4()
    secret_key_name = f"db-{project_id}-postgresql"
    existing_container = MagicMock()
    existing_container.labels = {
        "garagedeployer.project_id": str(project_id),
        "garagedeployer.db_type": "postgresql",
        "garagedeployer.db_user": "garagedeployer",
        "garagedeployer.db_name": "garagedeployer",
        "garagedeployer.db_port": "5432",
        "garagedeployer.secret_key": secret_key_name,
        "garagedeployer.service_id": str(service_id),
    }
    client = _mock_client()
    client.list_containers.return_value = [existing_container]

    secret_manager = _secret_manager(tmp_path)
    await secret_manager.store(secret_key_name, "existing-password")
    provisioner = DockerDatabaseProvisioner(
        secret_manager,
        client=client,
        databases_dir=tmp_path / "databases",
        health_check_retries=3,
        health_check_delay_seconds=0,
    )

    service = await provisioner.provision("postgresql", project_id)

    client.run_container.assert_not_called()
    assert service.id == service_id
    assert service.db_type == DatabaseType.POSTGRESQL


async def test_get_connection_string_returns_correct_url_for_postgresql(tmp_path: Path) -> None:
    project_id = uuid4()
    db_id = uuid4()
    hostname = f"gd-{project_id}-db-postgresql"
    container = MagicMock()
    container.name = hostname
    container.labels = {
        "garagedeployer.db_type": "postgresql",
        "garagedeployer.db_user": "garagedeployer",
        "garagedeployer.db_name": "garagedeployer",
        "garagedeployer.db_port": "5432",
        "garagedeployer.secret_key": "secret-key-1",
    }
    client = _mock_client()
    client.list_containers.return_value = [container]

    secret_manager = _secret_manager(tmp_path)
    await secret_manager.store("secret-key-1", "supersecret")
    provisioner = DockerDatabaseProvisioner(
        secret_manager, client=client, databases_dir=tmp_path / "databases"
    )

    result = await provisioner.get_connection_string(db_id)

    assert result == f"postgresql://garagedeployer:supersecret@{hostname}:5432/garagedeployer"


async def test_get_connection_string_raises_database_not_found_for_unknown_id(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    client.list_containers.return_value = []
    provisioner = _provisioner(client, tmp_path)

    with pytest.raises(DatabaseNotFoundError):
        await provisioner.get_connection_string(uuid4())


async def test_provision_applies_memory_and_cpu_limits_when_set(tmp_path: Path) -> None:
    client = _mock_client()
    provisioner = DockerDatabaseProvisioner(
        _secret_manager(tmp_path),
        client=client,
        databases_dir=tmp_path / "databases",
        health_check_retries=1,
        health_check_delay_seconds=0.0,
        memory_limit="256m",
        cpu_limit=1.5,
    )

    await provisioner.provision("postgresql", uuid4())

    _, kwargs = client.run_container.await_args
    assert kwargs["mem_limit"] == "256m"
    assert kwargs["nano_cpus"] == int(1.5 * 1_000_000_000)


async def test_provision_omits_resource_limits_when_unset(tmp_path: Path) -> None:
    client = _mock_client()
    provisioner = _provisioner(client, tmp_path)  # no limits

    await provisioner.provision("postgresql", uuid4())

    _, kwargs = client.run_container.await_args
    assert "mem_limit" not in kwargs
    assert "nano_cpus" not in kwargs


async def test_get_connection_string_returns_sqlite_url_from_file_path(tmp_path: Path) -> None:
    client = _mock_client()
    databases_dir = tmp_path / "databases"
    provisioner = DockerDatabaseProvisioner(
        _secret_manager(tmp_path), client=client, databases_dir=databases_dir
    )
    db_id = uuid4()
    sqlite_dir = databases_dir / "sqlite"
    sqlite_dir.mkdir(parents=True)
    db_path = sqlite_dir / f"{db_id}.sqlite3"
    db_path.touch()

    result = await provisioner.get_connection_string(db_id)

    assert result == f"sqlite:///{db_path.as_posix()}"
    client.list_containers.assert_not_called()


# --- deprovision ---------------------------------------------------------------------


def _database_service(db_type: DatabaseType) -> Service:
    return Service(name=f"db-{db_type.value}", type=ServiceType.DATABASE, db_type=db_type)


async def test_deprovision_removes_container_secret_and_data_dir(tmp_path: Path) -> None:
    client = _mock_client()
    secret_manager = _secret_manager(tmp_path)
    databases_dir = tmp_path / "databases"
    provisioner = DockerDatabaseProvisioner(
        secret_manager, client=client, databases_dir=databases_dir
    )
    project_id = uuid4()
    service = _database_service(DatabaseType.POSTGRESQL)

    await secret_manager.store(f"db-{project_id}-postgresql", "hunter2")
    data_dir = databases_dir / str(project_id) / "postgresql"
    data_dir.mkdir(parents=True)
    (data_dir / "pgdata").write_text("bytes")
    container = MagicMock()
    client.list_containers.return_value = [container]

    await provisioner.deprovision(service, project_id)

    client.list_containers.assert_awaited_once_with(
        filters={"name": f"gd-{project_id}-db-postgresql"}, all=True
    )
    client.remove_container.assert_awaited_once_with(container, force=True)
    assert not data_dir.exists()
    with pytest.raises(SecretNotFoundError):
        await secret_manager.retrieve(f"db-{project_id}-postgresql")


async def test_deprovision_is_idempotent_when_everything_is_already_gone(
    tmp_path: Path,
) -> None:
    client = _mock_client()  # list_containers already returns []
    provisioner = _provisioner(client, tmp_path)

    # No container, no secret, no data dir -- must not raise.
    await provisioner.deprovision(_database_service(DatabaseType.MYSQL), uuid4())

    client.remove_container.assert_not_called()


async def test_deprovision_sqlite_removes_the_database_file(tmp_path: Path) -> None:
    client = _mock_client()
    databases_dir = tmp_path / "databases"
    provisioner = DockerDatabaseProvisioner(
        _secret_manager(tmp_path), client=client, databases_dir=databases_dir
    )
    service = _database_service(DatabaseType.SQLITE)
    sqlite_dir = databases_dir / "sqlite"
    sqlite_dir.mkdir(parents=True)
    db_path = sqlite_dir / f"{service.id}.sqlite3"
    db_path.touch()

    await provisioner.deprovision(service, uuid4())

    assert not db_path.exists()
    client.list_containers.assert_not_called()


async def test_deprovision_sqlite_is_a_noop_when_file_is_missing(tmp_path: Path) -> None:
    client = _mock_client()
    provisioner = _provisioner(client, tmp_path)

    await provisioner.deprovision(_database_service(DatabaseType.SQLITE), uuid4())

    client.list_containers.assert_not_called()
