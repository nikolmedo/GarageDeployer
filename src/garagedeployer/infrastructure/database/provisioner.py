"""Docker implementation of the DatabaseProvisioner port.

Design notes:

- **Databases outlive app redeploys.** Unlike `DockerContainerOrchestrator.deploy()`,
  which always force-removes and recreates app-tier containers, this provisioner never
  tears down an existing, running database container: `provision()` is idempotent and
  reuses whatever is already there. Databases are never passed to
  `ContainerOrchestrator.deploy()` at all — see `DeployProject`.
- **Stateless connection lookup.** `get_connection_string` never caches a
  db_id -> container mapping; it rediscovers the container purely from the
  `garagedeployer.service_id` label, mirroring the discovery philosophy used by
  `DockerContainerOrchestrator.get_status`.
- **No host port publishing.** Database containers are only reachable via Docker's
  internal DNS on the project's shared network (`gd-net-{project_id}`), keyed by
  container name -- never published to the host.
"""

import asyncio
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import docker.errors as docker_errors

from garagedeployer.domain.exceptions import (
    DatabaseHealthCheckError,
    DatabaseNotFoundError,
    SecretNotFoundError,
    UnsupportedDatabaseTypeError,
)
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.secret_manager import SecretManager
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.docker.image_resolution import DB_BASE_IMAGES

_LABEL_MANAGED = "garagedeployer.managed"
_LABEL_PROJECT_ID = "garagedeployer.project_id"
_LABEL_DB_TYPE = "garagedeployer.db_type"
_LABEL_DB_USER = "garagedeployer.db_user"
_LABEL_DB_NAME = "garagedeployer.db_name"
_LABEL_DB_PORT = "garagedeployer.db_port"
_LABEL_SECRET_KEY = "garagedeployer.secret_key"
_LABEL_SERVICE_ID = "garagedeployer.service_id"


@dataclass(frozen=True)
class _DbConfig:
    """Static per-database-engine facts needed to run and connect to its container."""

    port: int
    volume_path: str
    user: str | None
    db_name: str | None


_CONTAINER_CONFIG: dict[DatabaseType, _DbConfig] = {
    DatabaseType.POSTGRESQL: _DbConfig(
        port=5432, volume_path="/var/lib/postgresql/data", user="garagedeployer",
        db_name="garagedeployer",
    ),
    DatabaseType.MYSQL: _DbConfig(
        port=3306, volume_path="/var/lib/mysql", user=None, db_name="garagedeployer"
    ),
    DatabaseType.REDIS: _DbConfig(port=6379, volume_path="/data", user=None, db_name=None),
    DatabaseType.MONGODB: _DbConfig(
        port=27017, volume_path="/data/db", user="garagedeployer", db_name=None
    ),
}


def _env_vars_for(db_type: DatabaseType, password: str) -> dict[str, str]:
    """Build the container environment variables that seed a database's credentials."""
    if db_type == DatabaseType.POSTGRESQL:
        return {
            "POSTGRES_PASSWORD": password,
            "POSTGRES_USER": "garagedeployer",
            "POSTGRES_DB": "garagedeployer",
        }
    if db_type == DatabaseType.MYSQL:
        return {"MYSQL_ROOT_PASSWORD": password, "MYSQL_DATABASE": "garagedeployer"}
    if db_type == DatabaseType.REDIS:
        return {}
    if db_type == DatabaseType.MONGODB:
        return {
            "MONGO_INITDB_ROOT_USERNAME": "garagedeployer",
            "MONGO_INITDB_ROOT_PASSWORD": password,
        }
    raise UnsupportedDatabaseTypeError(f"No environment mapping for database type {db_type!r}")


def _decode_output(output: Any) -> str:
    """Decode a docker-py exec_run output payload into a plain string."""
    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace")
    return str(output)


class DockerDatabaseProvisioner(DatabaseProvisioner):
    """Provisions, health-checks, and connects to project databases via Docker."""

    def __init__(
        self,
        secret_manager: SecretManager,
        client: DockerClient | None = None,
        databases_dir: Path = Path("data/databases"),
        health_check_retries: int = 10,
        health_check_delay_seconds: float = 1.0,
        memory_limit: str | None = None,
        cpu_limit: float | None = None,
    ) -> None:
        self._secret_manager = secret_manager
        self._client = client or DockerClient()
        self._databases_dir = databases_dir
        self._health_check_retries = health_check_retries
        self._health_check_delay = health_check_delay_seconds
        self._memory_limit = memory_limit
        self._cpu_limit = cpu_limit

    async def provision(self, db_type: str, project_id: UUID) -> Service:
        """Provision (or reuse) a database of the given type for a project."""
        try:
            db_type_enum = DatabaseType(db_type)
        except ValueError as exc:
            raise UnsupportedDatabaseTypeError(f"Unsupported database type: {db_type!r}") from exc

        if db_type_enum == DatabaseType.SQLITE:
            return self._provision_sqlite()

        return await self._provision_container(db_type_enum, project_id)

    async def get_connection_string(self, db_id: UUID) -> str:
        """Retrieve the connection string for a previously provisioned database."""
        sqlite_path = self._databases_dir / "sqlite" / f"{db_id}.sqlite3"
        if sqlite_path.exists():
            return f"sqlite:///{sqlite_path.as_posix()}"

        containers = await self._client.list_containers(
            filters={"label": f"{_LABEL_SERVICE_ID}={db_id}"}
        )
        if not containers:
            raise DatabaseNotFoundError(f"No database found with id {db_id}")

        container = containers[0]
        labels = container.labels
        db_type_enum = DatabaseType(labels[_LABEL_DB_TYPE])
        user = labels.get(_LABEL_DB_USER, "")
        db_name = labels.get(_LABEL_DB_NAME, "")
        port = labels[_LABEL_DB_PORT]
        password = await self._secret_manager.retrieve(labels[_LABEL_SECRET_KEY])
        hostname = (container.name or "").lstrip("/")

        return _build_connection_string(db_type_enum, user, password, hostname, port, db_name)

    async def deprovision(self, service: Service, project_id: UUID) -> None:
        """Tear down a provisioned database: container, secret, and on-disk data.

        Idempotent: every resource is derived from deterministic names
        (`gd-{project_id}-db-{db_type}` container, `db-{project_id}-{db_type}`
        secret, `databases_dir/{project_id}/{db_type}` data dir), so cleanup
        works even when the container is already gone, and already-missing
        resources are silent no-ops.
        """
        if service.db_type is None:
            return

        if service.db_type == DatabaseType.SQLITE:
            sqlite_path = self._databases_dir / "sqlite" / f"{service.id}.sqlite3"
            sqlite_path.unlink(missing_ok=True)
            return

        container_name = f"gd-{project_id}-db-{service.db_type.value}"
        containers = await self._client.list_containers(
            filters={"name": container_name}, all=True
        )
        for container in containers:
            try:
                await self._client.remove_container(container, force=True)
            except docker_errors.NotFound:
                pass  # already gone -- someone removed it out of band

        try:
            await self._secret_manager.delete(f"db-{project_id}-{service.db_type.value}")
        except SecretNotFoundError:
            pass  # never stored or already deleted

        shutil.rmtree(
            self._databases_dir / str(project_id) / service.db_type.value, ignore_errors=True
        )

    def _provision_sqlite(self) -> Service:
        """Create a file-backed SQLite database. No container is ever involved."""
        sqlite_dir = self._databases_dir / "sqlite"
        sqlite_dir.mkdir(parents=True, exist_ok=True)

        service = Service(name="db-sqlite", type=ServiceType.DATABASE, db_type=DatabaseType.SQLITE)
        db_path = sqlite_dir / f"{service.id}.sqlite3"
        if not db_path.exists():
            db_path.touch()

        service.env_vars = {"DATABASE_URL": f"sqlite:///{db_path.as_posix()}"}
        return service

    async def _provision_container(self, db_type_enum: DatabaseType, project_id: UUID) -> Service:
        network_name = f"gd-net-{project_id}"
        await self._ensure_network(project_id, network_name)

        container_name = f"gd-{project_id}-db-{db_type_enum.value}"
        existing = await self._client.list_containers(filters={"name": container_name}, all=False)
        if existing:
            container = existing[0]
            password = await self._secret_manager.retrieve(container.labels[_LABEL_SECRET_KEY])
            await self._wait_for_health(container, db_type_enum, password, project_id)
            return self._service_from_labels(container.labels, db_type_enum)

        password = await self._secret_manager.generate()
        secret_key_name = f"db-{project_id}-{db_type_enum.value}"
        await self._secret_manager.store(secret_key_name, password)

        config = _CONTAINER_CONFIG[db_type_enum]
        image = DB_BASE_IMAGES[db_type_enum]
        assert image is not None  # SQLITE (the only None entry) is handled separately.

        host_volume_dir = self._databases_dir / str(project_id) / db_type_enum.value
        host_volume_dir.mkdir(parents=True, exist_ok=True)
        volume_str = f"{host_volume_dir}:{config.volume_path}"

        service = Service(
            name=f"db-{db_type_enum.value}",
            type=ServiceType.DATABASE,
            db_type=db_type_enum,
            port_mapping={},
            env_vars={},
            volumes=[volume_str],
        )

        labels = {
            _LABEL_MANAGED: "true",
            _LABEL_PROJECT_ID: str(project_id),
            _LABEL_DB_TYPE: db_type_enum.value,
            _LABEL_DB_USER: config.user or "root",
            _LABEL_DB_NAME: config.db_name or "",
            _LABEL_DB_PORT: str(config.port),
            _LABEL_SECRET_KEY: secret_key_name,
            _LABEL_SERVICE_ID: str(service.id),
        }

        run_kwargs: dict[str, Any] = {
            "network": network_name,
            "environment": _env_vars_for(db_type_enum, password),
            "volumes": [volume_str],
            "labels": labels,
            "detach": True,
        }
        if db_type_enum == DatabaseType.REDIS:
            run_kwargs["command"] = ["redis-server", "--requirepass", password]
        if self._memory_limit is not None:
            run_kwargs["mem_limit"] = self._memory_limit
        if self._cpu_limit is not None:
            run_kwargs["nano_cpus"] = int(self._cpu_limit * 1_000_000_000)

        container = await self._client.run_container(image, name=container_name, **run_kwargs)

        await self._wait_for_health(container, db_type_enum, password, project_id)
        return service

    def _service_from_labels(self, labels: dict[str, str], db_type_enum: DatabaseType) -> Service:
        """Reconstruct the Service a fresh `provision()` call would have returned."""
        config = _CONTAINER_CONFIG[db_type_enum]
        project_id = labels[_LABEL_PROJECT_ID]
        host_volume_dir = self._databases_dir / project_id / db_type_enum.value
        volume_str = f"{host_volume_dir}:{config.volume_path}"

        return Service(
            id=UUID(labels[_LABEL_SERVICE_ID]),
            name=f"db-{db_type_enum.value}",
            type=ServiceType.DATABASE,
            db_type=db_type_enum,
            port_mapping={},
            env_vars={},
            volumes=[volume_str],
        )

    async def _ensure_network(self, project_id: UUID, network_name: str) -> None:
        """Create the project's shared network if it doesn't already exist."""
        existing = await self._client.list_networks(
            filters={"label": f"{_LABEL_PROJECT_ID}={project_id}"}
        )
        if existing:
            return
        await self._client.create_network(
            network_name,
            driver="bridge",
            labels={_LABEL_MANAGED: "true", _LABEL_PROJECT_ID: str(project_id)},
        )

    async def _wait_for_health(
        self, container: Any, db_type_enum: DatabaseType, password: str, project_id: UUID
    ) -> None:
        """Poll the container's health check until it succeeds or retries are exhausted."""
        for _attempt in range(self._health_check_retries):
            if await self._check_health(container, db_type_enum, password):
                return
            await asyncio.sleep(self._health_check_delay)

        raise DatabaseHealthCheckError(
            f"Database {db_type_enum.value} for project {project_id} failed health check "
            f"after {self._health_check_retries} retries"
        )

    async def _check_health(
        self, container: Any, db_type_enum: DatabaseType, password: str
    ) -> bool:
        if db_type_enum == DatabaseType.POSTGRESQL:
            result = await self._client.exec_run(container, ["pg_isready", "-U", "garagedeployer"])
            return bool(result.exit_code == 0)
        if db_type_enum == DatabaseType.MYSQL:
            result = await self._client.exec_run(
                container, ["mysqladmin", "ping", "-uroot", f"-p{password}", "--silent"]
            )
            return bool(result.exit_code == 0)
        if db_type_enum == DatabaseType.REDIS:
            result = await self._client.exec_run(container, ["redis-cli", "-a", password, "ping"])
            return "PONG" in _decode_output(result.output)
        if db_type_enum == DatabaseType.MONGODB:
            result = await self._client.exec_run(
                container, ["mongosh", "--quiet", "--eval", "db.adminCommand('ping').ok"]
            )
            return "1" in _decode_output(result.output)
        raise UnsupportedDatabaseTypeError(
            f"No health check defined for database type {db_type_enum.value!r}"
        )


def _build_connection_string(
    db_type_enum: DatabaseType, user: str, password: str, hostname: str, port: str, db_name: str
) -> str:
    if db_type_enum == DatabaseType.POSTGRESQL:
        return f"postgresql://{user}:{password}@{hostname}:{port}/{db_name}"
    if db_type_enum == DatabaseType.MYSQL:
        return f"mysql://{user or 'root'}:{password}@{hostname}:{port}/{db_name}"
    if db_type_enum == DatabaseType.REDIS:
        return f"redis://:{password}@{hostname}:{port}/0"
    if db_type_enum == DatabaseType.MONGODB:
        return f"mongodb://{user}:{password}@{hostname}:{port}/"
    raise UnsupportedDatabaseTypeError(
        f"No connection string format for database type {db_type_enum.value!r}"
    )
