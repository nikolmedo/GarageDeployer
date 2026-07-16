"""Routes for triggering builds, checking build status, and streaming build logs."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status

from garagedeployer.api.dependencies import get_build_image_use_case, get_monitor_project_use_case
from garagedeployer.api.schemas import BuildRequest, BuildResponse
from garagedeployer.api.security import require_api_key, require_api_key_ws
from garagedeployer.application.use_cases.build_image import BuildImage
from garagedeployer.application.use_cases.monitor_project import MonitorProject
from garagedeployer.domain.models.build import BuildStatus

router = APIRouter(tags=["builds"])

_POLL_INTERVAL_SECONDS = 1.0


@router.post(
    "/projects/{project_id}/builds",
    response_model=BuildResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_build(
    project_id: UUID,
    body: BuildRequest,
    use_case: BuildImage = Depends(get_build_image_use_case),
    _: None = Depends(require_api_key),
) -> BuildResponse:
    """Trigger a build of a specific generation for a project."""
    build = await use_case.execute(project_id, body.generation_id)
    return BuildResponse.from_domain(build)


@router.get("/projects/{project_id}/builds", response_model=list[BuildResponse])
async def list_builds(
    project_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> list[BuildResponse]:
    """List every build belonging to a project."""
    builds = await use_case.list_builds(project_id)
    return [BuildResponse.from_domain(b) for b in builds]


@router.get("/projects/{project_id}/builds/{build_id}", response_model=BuildResponse)
async def get_build(
    project_id: UUID,
    build_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> BuildResponse:
    """Retrieve the current status of a build."""
    build = await use_case.get_build_status(project_id, build_id)
    return BuildResponse.from_domain(build)


@router.websocket("/projects/{project_id}/builds/{build_id}/logs")
async def stream_build_logs(
    websocket: WebSocket,
    project_id: UUID,
    build_id: UUID,
    monitor: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key_ws),
) -> None:
    """Poll build status and stream new log lines until the build completes.

    Poll-and-close, not fire-and-forget streaming: there is no separate log-push
    mechanism from the build pipeline (builds run synchronously to completion inside
    `BuildImage.execute`, see module docstring reasoning in `application/use_cases`),
    so this handler polls `MonitorProject.get_build_status` on an interval, sends any
    newly appended log lines, and closes the socket once the build reaches a terminal
    status (SUCCESS or FAILED).
    """
    await websocket.accept()
    sent = 0
    try:
        while True:
            build = await monitor.get_build_status(project_id, build_id)
            for line in build.logs[sent:]:
                await websocket.send_text(line)
            sent = len(build.logs)
            if build.status in (BuildStatus.SUCCESS, BuildStatus.FAILED):
                await websocket.send_json({"event": "complete", "status": build.status.value})
                break
            await asyncio.sleep(_POLL_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass  # already closed
