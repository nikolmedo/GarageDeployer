"""Thin async wrapper around docker-py's synchronous `docker.DockerClient`.

No domain logic and no exception translation live here — this module only bridges
the blocking `docker-py` SDK onto asyncio via `asyncio.to_thread`. Exception
translation into domain exceptions happens one layer up, in `adapter.py` and
`registry.py`, which know the domain-meaningful operation being attempted.
"""

import asyncio
from typing import Any

import docker


class DockerClient:
    """Async facade over `docker.DockerClient`. Accepts an injected client for tests."""

    def __init__(self, client: "docker.DockerClient | None" = None) -> None:
        self._client = client or docker.from_env()

    async def create_network(
        self, name: str, *, driver: str = "bridge", labels: dict[str, str] | None = None
    ) -> Any:
        return await asyncio.to_thread(
            self._client.networks.create, name, driver=driver, labels=labels or {}
        )

    async def list_networks(self, *, filters: dict[str, Any] | None = None) -> list[Any]:
        result: list[Any] = await asyncio.to_thread(self._client.networks.list, filters=filters)
        return result

    async def remove_network(self, network: Any) -> None:
        await asyncio.to_thread(network.remove)

    async def pull_image(self, repository: str, tag: str = "latest") -> Any:
        return await asyncio.to_thread(self._client.images.pull, repository, tag=tag)

    async def build_image(self, path: str, tag: str, dockerfile: str = "Dockerfile") -> Any:
        return await asyncio.to_thread(
            self._client.images.build, path=path, tag=tag, dockerfile=dockerfile
        )

    async def run_container(self, image: str, *, name: str, **kwargs: Any) -> Any:
        return await asyncio.to_thread(self._client.containers.run, image, name=name, **kwargs)

    async def list_containers(
        self, *, filters: dict[str, Any] | None = None, all: bool = True
    ) -> list[Any]:
        result: list[Any] = await asyncio.to_thread(
            self._client.containers.list, filters=filters, all=all
        )
        return result

    async def stop_container(self, container: Any) -> None:
        await asyncio.to_thread(container.stop)

    async def remove_container(self, container: Any, *, force: bool = True) -> None:
        await asyncio.to_thread(container.remove, force=force)

    async def reload_container(self, container: Any) -> None:
        await asyncio.to_thread(container.reload)

    async def tag_image(self, image: Any, repository: str, tag: str = "latest") -> bool:
        result: bool = await asyncio.to_thread(image.tag, repository, tag=tag)
        return result

    async def push_image(self, repository: str, tag: str = "latest") -> str:
        result: str = await asyncio.to_thread(self._client.images.push, repository, tag=tag)
        return result

    async def build_image_with_logs(
        self,
        path: str,
        tag: str,
        dockerfile: str = "Dockerfile",
        labels: dict[str, str] | None = None,
    ) -> tuple[Any, list[str]]:
        def _build() -> tuple[Any, list[str]]:
            image, log_stream = self._client.images.build(
                path=path, tag=tag, dockerfile=dockerfile, labels=labels or {}, rm=True
            )
            lines = [c["stream"].strip() for c in log_stream if c.get("stream", "").strip()]
            return image, lines

        result: tuple[Any, list[str]] = await asyncio.to_thread(_build)
        return result

    async def list_images(self, *, filters: dict[str, Any] | None = None) -> list[Any]:
        result: list[Any] = await asyncio.to_thread(self._client.images.list, filters=filters)
        return result

    async def remove_image(self, image_id: str, *, force: bool = True) -> None:
        await asyncio.to_thread(self._client.images.remove, image_id, force=force)

    async def exec_run(self, container: Any, cmd: str | list[str]) -> Any:
        return await asyncio.to_thread(container.exec_run, cmd)

    async def ping(self) -> bool:
        result: bool = await asyncio.to_thread(self._client.ping)
        return result
