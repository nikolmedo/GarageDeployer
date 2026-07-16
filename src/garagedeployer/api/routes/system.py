"""System/observability routes.

DOCUMENTED EXCEPTION to the "routes depend only on use cases" rule: the
images/containers endpoints below inject `DockerClient` directly via
`Depends(get_docker_client)` instead of going through a use case, and the
update endpoint constructs `UpdateChecker` directly. There is no domain port
for "list all Docker images/containers on the host" or "is a newer release
published on GitHub" -- neither is a domain concept (no use case needs them),
they are pure infrastructure observability for operators. Every other route
module in this package depends exclusively on application-layer use cases.
"""

import shutil
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from garagedeployer import __version__
from garagedeployer.api.dependencies import get_docker_client, get_monitor_project_use_case
from garagedeployer.api.security import require_api_key
from garagedeployer.application.use_cases.monitor_project import MonitorProject
from garagedeployer.config import Settings, get_settings
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.updates.checker import UpdateChecker, UpdateCheckError

router = APIRouter(tags=["system"])


@router.get("/system/health")
async def system_health(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Liveness check for the API, plus disk-usage observability.

    Deliberately UNAUTHENTICATED (like the top-level /health) so operators and
    uptime probes can hit it without credentials.
    """
    # data_dir may not exist yet on a fresh install (it's created lazily at startup);
    # fall back to the current working directory, which is on the same filesystem.
    disk_target = settings.data_dir if settings.data_dir.exists() else Path(".")
    usage = shutil.disk_usage(disk_target)
    percent_used = usage.used / usage.total * 100
    disk = {
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "percent_used": round(percent_used, 1),
        "warning": percent_used >= settings.disk_warning_threshold_percent,
    }
    return {"status": "ok", "version": __version__, "disk": disk}


@router.get("/system/update")
async def check_for_update(
    settings: Settings = Depends(get_settings),
    _: None = Depends(require_api_key),
) -> dict[str, Any]:
    """Compare the running version against the latest GitHub release."""
    checker = UpdateChecker(
        repo=settings.github_repo,
        current_version=__version__,
        timeout_seconds=settings.update_check_timeout_seconds,
    )
    try:
        result = await checker.check()
    except UpdateCheckError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "current_version": result.current_version,
        "latest_version": result.latest_version,
        "update_available": result.update_available,
        "release_url": result.release_url,
        "release_notes": result.release_notes,
    }


@router.get("/system/resources/{project_id}")
async def get_resource_estimate(
    project_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> dict[str, int]:
    """Return the estimated CPU/memory needs of a project's services."""
    return await use_case.get_resource_estimate(project_id)


@router.get("/system/images")
async def list_images(
    client: DockerClient = Depends(get_docker_client),
    _: None = Depends(require_api_key),
) -> list[dict[str, Any]]:
    """List every Docker image on the host (infra observability, no domain port)."""
    images = await client.list_images()
    return [{"id": img.id, "tags": img.tags} for img in images]


@router.get("/system/containers")
async def list_containers(
    client: DockerClient = Depends(get_docker_client),
    _: None = Depends(require_api_key),
) -> list[dict[str, Any]]:
    """List every Docker container on the host (infra observability, no domain port)."""
    containers = await client.list_containers(all=True)
    return [{"id": c.id, "name": c.name, "status": c.status} for c in containers]
