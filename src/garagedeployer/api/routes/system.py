"""System/observability routes.

DOCUMENTED EXCEPTION to the "routes depend only on use cases" rule: the
images/containers endpoints below inject `DockerClient` directly via
`Depends(get_docker_client)` instead of going through a use case. There is no
domain port for "list all Docker images/containers on the host" -- it isn't a
domain concept (no use case needs it), it's pure infrastructure observability for
operators. Every other route module in this package depends exclusively on
application-layer use cases.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends

from garagedeployer.api.dependencies import get_docker_client, get_monitor_project_use_case
from garagedeployer.application.use_cases.monitor_project import MonitorProject
from garagedeployer.infrastructure.docker.client import DockerClient

router = APIRouter(tags=["system"])


@router.get("/system/health")
async def system_health() -> dict[str, str]:
    """Liveness check for the API, namespaced under /api/v1 (distinct from /health)."""
    return {"status": "ok", "version": "0.1.0"}


@router.get("/system/resources/{project_id}")
async def get_resource_estimate(
    project_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
) -> dict[str, int]:
    """Return the estimated CPU/memory needs of a project's services."""
    return await use_case.get_resource_estimate(project_id)


@router.get("/system/images")
async def list_images(
    client: DockerClient = Depends(get_docker_client),
) -> list[dict[str, Any]]:
    """List every Docker image on the host (infra observability, no domain port)."""
    images = await client.list_images()
    return [{"id": img.id, "tags": img.tags} for img in images]


@router.get("/system/containers")
async def list_containers(
    client: DockerClient = Depends(get_docker_client),
) -> list[dict[str, Any]]:
    """List every Docker container on the host (infra observability, no domain port)."""
    containers = await client.list_containers(all=True)
    return [{"id": c.id, "name": c.name, "status": c.status} for c in containers]
