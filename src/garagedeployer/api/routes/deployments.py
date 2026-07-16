"""Routes for deploying projects and managing/monitoring deployments."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status

from garagedeployer.api.dependencies import (
    get_deploy_project_use_case,
    get_monitor_project_use_case,
    get_stop_deployment_use_case,
)
from garagedeployer.api.schemas import DeploymentResponse
from garagedeployer.api.security import require_api_key, require_api_key_ws
from garagedeployer.application.use_cases.deploy_project import DeployProject
from garagedeployer.application.use_cases.monitor_project import MonitorProject
from garagedeployer.application.use_cases.stop_deployment import StopDeployment
from garagedeployer.domain.models.deployment import DeploymentStatus

router = APIRouter(tags=["deployments"])

_POLL_INTERVAL_SECONDS = 1.0
_TERMINAL_STATUSES = (DeploymentStatus.RUNNING, DeploymentStatus.FAILED, DeploymentStatus.STOPPED)


@router.post(
    "/projects/{project_id}/deploy",
    response_model=DeploymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def deploy_project(
    project_id: UUID,
    use_case: DeployProject = Depends(get_deploy_project_use_case),
    _: None = Depends(require_api_key),
) -> DeploymentResponse:
    """Provision a project's databases and deploy its application tier."""
    deployment = await use_case.execute(project_id)
    return DeploymentResponse.from_domain(deployment)


@router.get("/projects/{project_id}/deployments", response_model=list[DeploymentResponse])
async def list_deployments(
    project_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> list[DeploymentResponse]:
    """List the project's deployments (currently 0 or 1 -- the persisted current one)."""
    deployments = await use_case.list_deployments(project_id)
    return [DeploymentResponse.from_domain(d) for d in deployments]


@router.post("/deployments/{deployment_id}/stop", response_model=DeploymentResponse)
async def stop_deployment(
    deployment_id: UUID,
    use_case: StopDeployment = Depends(get_stop_deployment_use_case),
    _: None = Depends(require_api_key),
) -> DeploymentResponse:
    """Stop a running deployment."""
    deployment = await use_case.execute(deployment_id)
    return DeploymentResponse.from_domain(deployment)


@router.get("/deployments/{deployment_id}", response_model=DeploymentResponse)
async def get_deployment(
    deployment_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> DeploymentResponse:
    """Retrieve the current status of a deployment."""
    deployment = await use_case.get_deployment_status(deployment_id)
    return DeploymentResponse.from_domain(deployment)


@router.websocket("/deployments/{deployment_id}/status")
async def stream_deployment_status(
    websocket: WebSocket,
    deployment_id: UUID,
    monitor: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key_ws),
) -> None:
    """Poll deployment status and stream it until it reaches a terminal state.

    Same poll-and-close pattern as `stream_build_logs`: there is no push-based
    status feed from `ContainerOrchestrator`, so this polls `get_deployment_status`
    on an interval and closes once the deployment reaches RUNNING, FAILED, or
    STOPPED.
    """
    await websocket.accept()
    try:
        while True:
            deployment = await monitor.get_deployment_status(deployment_id)
            response = DeploymentResponse.from_domain(deployment)
            await websocket.send_json(response.model_dump(mode="json"))
            if deployment.status in _TERMINAL_STATUSES:
                break
            await asyncio.sleep(_POLL_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass  # already closed
