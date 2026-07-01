"""Local Docker registry adapter.

Provides a stable naming convention for project/service images pushed to a
locally-running registry (e.g. `registry:2` container), so the Docker
orchestrator can push freshly-built images and later pull them back by
reference instead of rebuilding on every deploy.
"""

from typing import Any
from uuid import UUID

import docker.errors as docker_errors

from garagedeployer.domain.exceptions import ImagePullError, ImagePushError
from garagedeployer.infrastructure.docker.client import DockerClient


class LocalDockerRegistry:
    """Push/pull project images to/from a local Docker registry."""

    def __init__(self, client: DockerClient, host: str = "localhost", port: int = 5000) -> None:
        self._client = client
        self._host = host
        self._port = port

    @property
    def registry_url(self) -> str:
        return f"{self._host}:{self._port}"

    def repository_for(self, project_id: UUID, service_name: str) -> str:
        return f"{self.registry_url}/{project_id}/{service_name}"

    async def push(
        self, image: Any, project_id: UUID, service_name: str, tag: str = "latest"
    ) -> str:
        repository = self.repository_for(project_id, service_name)
        try:
            await self._client.tag_image(image, repository, tag)
            await self._client.push_image(repository, tag)
        except (docker_errors.APIError, docker_errors.DockerException) as exc:
            raise ImagePushError(
                f"Failed to push image for service '{service_name}' of project {project_id}: {exc}"
            ) from exc
        return f"{repository}:{tag}"

    async def pull(self, project_id: UUID, service_name: str, tag: str = "latest") -> Any:
        repository = self.repository_for(project_id, service_name)
        try:
            return await self._client.pull_image(repository, tag)
        except (
            docker_errors.NotFound,
            docker_errors.ImageNotFound,
            docker_errors.APIError,
        ) as exc:
            raise ImagePullError(
                f"Failed to pull image for service '{service_name}' of project {project_id}: {exc}"
            ) from exc
