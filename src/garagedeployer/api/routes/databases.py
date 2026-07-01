"""Routes for provisioning databases and retrieving connection strings."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from garagedeployer.api.dependencies import get_add_database_use_case, get_monitor_project_use_case
from garagedeployer.api.schemas import (
    ConnectionStringResponse,
    ProvisionDatabaseRequest,
    ServiceResponse,
)
from garagedeployer.application.use_cases.add_database import AddDatabase
from garagedeployer.application.use_cases.monitor_project import MonitorProject

router = APIRouter(tags=["databases"])


@router.post(
    "/projects/{project_id}/databases",
    response_model=ServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def provision_database(
    project_id: UUID,
    body: ProvisionDatabaseRequest,
    use_case: AddDatabase = Depends(get_add_database_use_case),
) -> ServiceResponse:
    """Provision a database and attach it to a project as a service."""
    service = await use_case.execute(project_id, body.db_type)
    return ServiceResponse.from_domain(service)


@router.get("/databases/{db_id}/connection-string", response_model=ConnectionStringResponse)
async def get_connection_string(
    db_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
) -> ConnectionStringResponse:
    """WARNING: exposes a raw, password-bearing connection string over unauthenticated
    HTTP. Authentication is a Phase 8 concern -- do not expose this endpoint publicly
    before then.
    """
    connection_string = await use_case.get_connection_string(db_id)
    return ConnectionStringResponse(connection_string=connection_string)


@router.delete("/databases/{db_id}")
async def deprovision_database(db_id: UUID) -> None:
    """Deprovisioning is not supported.

    Known gap: `DatabaseProvisioner` has no deprovision method (see Phase 5), so
    this endpoint always returns 501.
    """
    raise HTTPException(
        status_code=501,
        detail="Database deprovisioning is not supported: the DatabaseProvisioner "
        "port has no deprovision method (see Phase 5).",
    )
