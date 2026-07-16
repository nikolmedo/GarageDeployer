"""Docker implementation of the ContainerOrchestrator port.

Design notes:

- **Stateless deployment discovery.** No deployment<->container mapping is persisted
  anywhere. `get_status`/`stop` rediscover everything purely from Docker labels
  (`garagedeployer.*`) attached to networks/containers at creation time. Docker itself
  is the source of truth.
- **Stop != remove.** `stop()` only stops containers; it never removes them. This is
  what makes a `STOPPED` deployment observable afterwards via `get_status()` — the
  containers (and their exit codes) are still there to inspect.
- **Image resolution.** `Service` has no `image` field (Phase 1 decision). Database
  and cache services get a canonical base image keyed by type/db_type. Application
  services (WEB_APP/API_BACKEND/WORKER) are resolved by pulling from the local
  registry first, falling back to a generic Dockerfile build (via
  `ConfigGenerator.generate_dockerfile`) + push when no image exists yet.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import docker.errors as docker_errors

from garagedeployer.domain.exceptions import (
    ContainerStartError,
    ContainerStopError,
    DeploymentFailedError,
    DeploymentNotFoundError,
    ImageBuildError,
    ImagePullError,
    NetworkCreationError,
)
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.services.config_generator import ConfigGenerator
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.docker.image_resolution import (
    is_sqlite_skip,
    resolve_static_image,
)
from garagedeployer.infrastructure.docker.registry import LocalDockerRegistry

_LABEL_MANAGED = "garagedeployer.managed"
_LABEL_PROJECT_ID = "garagedeployer.project_id"
_LABEL_DEPLOYMENT_ID = "garagedeployer.deployment_id"
_LABEL_DEPLOYMENT_NAME = "garagedeployer.deployment_name"
_LABEL_DEPLOYMENT_CREATED_AT = "garagedeployer.deployment_created_at"
_LABEL_SERVICE_ID = "garagedeployer.service_id"
_LABEL_SERVICE_NAME = "garagedeployer.service_name"

# Deployment ordering: databases/caches first, then backend workers, then web apps.
_SERVICE_ORDER: dict[ServiceType, int] = {
    ServiceType.DATABASE: 0,
    ServiceType.CACHE: 0,
    ServiceType.API_BACKEND: 1,
    ServiceType.WORKER: 1,
    ServiceType.WEB_APP: 2,
}


def _labels_for_container(
    project: Project, deployment: Deployment, service: Service
) -> dict[str, str]:
    return {
        _LABEL_MANAGED: "true",
        _LABEL_PROJECT_ID: str(project.id),
        _LABEL_DEPLOYMENT_ID: str(deployment.id),
        _LABEL_DEPLOYMENT_NAME: deployment.name,
        _LABEL_DEPLOYMENT_CREATED_AT: deployment.created_at.isoformat(),
        _LABEL_SERVICE_ID: str(service.id),
        _LABEL_SERVICE_NAME: service.name,
    }


class DockerContainerOrchestrator(ContainerOrchestrator):
    """Deploys, stops, and inspects project deployments via the Docker Engine API."""

    def __init__(
        self,
        client: DockerClient | None = None,
        registry: LocalDockerRegistry | None = None,
        builds_dir: Path = Path("data/builds"),
        memory_limit: str | None = None,
        cpu_limit: float | None = None,
    ) -> None:
        self._client = client or DockerClient()
        self._registry = registry or LocalDockerRegistry(self._client)
        self._builds_dir = builds_dir
        self._memory_limit = memory_limit
        self._cpu_limit = cpu_limit

    async def create_network(self, project_id: UUID) -> str:
        """Create (or reuse) an isolated bridge network for a project."""
        try:
            existing = await self._client.list_networks(
                filters={"label": f"{_LABEL_PROJECT_ID}={project_id}"}
            )
            if existing:
                return str(existing[0].id)

            network = await self._client.create_network(
                f"gd-net-{project_id}",
                driver="bridge",
                labels={_LABEL_MANAGED: "true", _LABEL_PROJECT_ID: str(project_id)},
            )
            return str(network.id)
        except docker_errors.DockerException as exc:
            raise NetworkCreationError(
                f"Failed to create network for project {project_id}: {exc}"
            ) from exc

    async def teardown_project(self, project_id: UUID) -> None:
        """Remove every container and network labeled for a project.

        Containers go first (force-removed, running or not), then the project's
        networks -- a network cannot be removed while containers are attached.
        Idempotent: NotFound means someone already removed the resource, which is
        the outcome we wanted; other Docker errors propagate to the caller.
        """
        label_filter = {"label": f"{_LABEL_PROJECT_ID}={project_id}"}
        containers = await self._client.list_containers(filters=label_filter, all=True)
        for container in containers:
            try:
                await self._client.remove_container(container, force=True)
            except docker_errors.NotFound:
                pass
        networks = await self._client.list_networks(filters=label_filter)
        for network in networks:
            try:
                await self._client.remove_network(network)
            except docker_errors.NotFound:
                pass

    async def deploy(self, project: Project) -> Deployment:
        """Deploy every non-SQLite service of a project, network included."""
        deployment = Deployment(
            id=uuid4(),
            project_id=project.id,
            name=f"{project.name}-deployment",
            status=DeploymentStatus.PENDING,
            container_refs={},
            created_at=datetime.now(UTC),
        )
        network_name = f"gd-net-{project.id}"
        await self.create_network(project.id)

        ordered_services = sorted(project.services, key=lambda s: _SERVICE_ORDER.get(s.type, 3))
        container_refs: dict[str, str] = {}
        started_containers: list[Any] = []

        try:
            for service in ordered_services:
                if is_sqlite_skip(service):
                    continue

                image = await self._resolve_image(project, service)
                container_name = f"gd-{project.id}-{service.name}"
                await self._remove_stale_container(container_name)

                run_kwargs: dict[str, Any] = {
                    "network": network_name,
                    "ports": {
                        f"{container_port}/tcp": host_port
                        for container_port, host_port in service.port_mapping.items()
                    },
                    "environment": service.env_vars,
                    "volumes": service.volumes,
                    "labels": _labels_for_container(project, deployment, service),
                    "detach": True,
                }
                if self._memory_limit is not None:
                    run_kwargs["mem_limit"] = self._memory_limit
                if self._cpu_limit is not None:
                    run_kwargs["nano_cpus"] = int(self._cpu_limit * 1_000_000_000)

                try:
                    container = await self._client.run_container(
                        image, name=container_name, **run_kwargs
                    )
                except docker_errors.DockerException as exc:
                    raise ContainerStartError(
                        f"Failed to start container for service '{service.name}': {exc}"
                    ) from exc

                started_containers.append(container)
                container_refs[service.name] = str(container.id)
        except Exception as exc:
            await self._rollback(started_containers)
            raise DeploymentFailedError(f"Failed to deploy project {project.id}: {exc}") from exc

        return Deployment(
            id=deployment.id,
            project_id=deployment.project_id,
            name=deployment.name,
            status=DeploymentStatus.RUNNING,
            container_refs=container_refs,
            created_at=deployment.created_at,
        )

    async def stop(self, deployment_id: UUID) -> None:
        """Stop (without removing) every container of a deployment."""
        containers = await self._client.list_containers(
            filters={"label": f"{_LABEL_DEPLOYMENT_ID}={deployment_id}"}, all=True
        )
        if not containers:
            raise DeploymentNotFoundError(f"No containers found for deployment {deployment_id}")

        try:
            for container in containers:
                await self._client.stop_container(container)
        except docker_errors.DockerException as exc:
            raise ContainerStopError(
                f"Failed to stop deployment {deployment_id}: {exc}"
            ) from exc

    async def get_status(self, deployment_id: UUID) -> Deployment:
        """Rediscover a deployment's current state purely from container labels."""
        containers = await self._client.list_containers(
            filters={"label": f"{_LABEL_DEPLOYMENT_ID}={deployment_id}"}, all=True
        )
        if not containers:
            raise DeploymentNotFoundError(f"No containers found for deployment {deployment_id}")

        for container in containers:
            await self._client.reload_container(container)

        first_labels = containers[0].labels
        project_id = UUID(first_labels[_LABEL_PROJECT_ID])
        name = first_labels[_LABEL_DEPLOYMENT_NAME]
        created_at = datetime.fromisoformat(first_labels[_LABEL_DEPLOYMENT_CREATED_AT])
        container_refs = {c.labels[_LABEL_SERVICE_NAME]: str(c.id) for c in containers}

        return Deployment(
            id=deployment_id,
            project_id=project_id,
            name=name,
            status=_aggregate_status(containers),
            container_refs=container_refs,
            created_at=created_at,
        )

    async def _resolve_image(self, project: Project, service: Service) -> str:
        """Resolve the image reference to run a service's container from."""
        static_image = resolve_static_image(service)
        if static_image is not None:
            return static_image

        # WEB_APP / API_BACKEND / WORKER: pull from the local registry, or build+push.
        repository = self._registry.repository_for(project.id, service.name)
        try:
            await self._client.pull_image(repository, "latest")
            return f"{repository}:latest"
        except docker_errors.NotFound:
            pass
        except docker_errors.DockerException as exc:
            raise ImagePullError(
                f"Failed to pull image for service '{service.name}': {exc}"
            ) from exc

        build_dir = self._builds_dir / str(project.id) / str(service.id)
        build_dir.mkdir(parents=True, exist_ok=True)
        (build_dir / "Dockerfile").write_text(ConfigGenerator.generate_dockerfile(service))
        try:
            built = await self._client.build_image(path=str(build_dir), tag=repository)
            image_obj = built[0] if isinstance(built, tuple) else built
            await self._registry.push(image_obj, project.id, service.name)
        except docker_errors.DockerException as exc:
            raise ImageBuildError(
                f"Failed to build image for service '{service.name}': {exc}"
            ) from exc

        return f"{repository}:latest"

    async def _remove_stale_container(self, container_name: str) -> None:
        """Force-remove any pre-existing container with this name, ignoring absence."""
        existing = await self._client.list_containers(filters={"name": container_name}, all=True)
        for container in existing:
            try:
                await self._client.remove_container(container, force=True)
            except docker_errors.NotFound:
                pass

    async def _rollback(self, started_containers: list[Any]) -> None:
        """Best-effort teardown of containers started during a failed `deploy` call."""
        for container in started_containers:
            try:
                await self._client.stop_container(container)
                await self._client.remove_container(container, force=True)
            except Exception:  # noqa: BLE001 - rollback must never mask the original error
                pass


def _aggregate_status(containers: list[Any]) -> DeploymentStatus:
    statuses = [c.status for c in containers]

    if all(status == "running" for status in statuses):
        return DeploymentStatus.RUNNING

    if all(status == "exited" for status in statuses) and all(
        c.attrs["State"]["ExitCode"] == 0 for c in containers
    ):
        return DeploymentStatus.STOPPED

    for container, status in zip(containers, statuses, strict=True):
        if status in ("exited", "dead") and container.attrs["State"]["ExitCode"] != 0:
            return DeploymentStatus.FAILED

    return DeploymentStatus.IN_PROGRESS
