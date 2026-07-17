"""Routes for creating, listing, retrieving, and deleting projects."""

from uuid import UUID

from fastapi import APIRouter, Depends, status

from garagedeployer.api.dependencies import (
    get_create_project_use_case,
    get_delete_project_use_case,
    get_get_project_use_case,
    get_import_project_use_case,
    get_list_projects_use_case,
)
from garagedeployer.api.schemas import (
    CreateProjectRequest,
    ImportProjectRequest,
    ProjectResponse,
)
from garagedeployer.application.use_cases.create_project import CreateProject
from garagedeployer.application.use_cases.delete_project import DeleteProject
from garagedeployer.application.use_cases.get_project import GetProject
from garagedeployer.application.use_cases.import_project import ImportProject
from garagedeployer.application.use_cases.list_projects import ListProjects
from garagedeployer.domain.models.service import Service

router = APIRouter(tags=["projects"])


@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: CreateProjectRequest,
    use_case: CreateProject = Depends(get_create_project_use_case),
) -> ProjectResponse:
    """Create a new project, optionally with an initial set of services."""
    services = [
        Service(
            name=s.name,
            type=s.type,
            db_type=s.db_type,
            port_mapping=s.port_mapping,
            env_vars=s.env_vars,
            volumes=s.volumes,
        )
        for s in body.services
    ]
    project = await use_case.execute(body.name, services)
    return ProjectResponse.from_domain(project)


# NOTE: registered before "/projects/{project_id}" so the literal "import"
# segment is never captured by the UUID path parameter.
@router.post(
    "/projects/import", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED
)
async def import_project(
    body: ImportProjectRequest,
    use_case: ImportProject = Depends(get_import_project_use_case),
) -> ProjectResponse:
    """Import an existing git repository (https:// only) as a new project."""
    project = await use_case.execute(body.name, body.git_url)
    return ProjectResponse.from_domain(project)


@router.get("/projects", response_model=list[ProjectResponse])
async def list_projects(
    use_case: ListProjects = Depends(get_list_projects_use_case),
) -> list[ProjectResponse]:
    """List every known project."""
    projects = await use_case.execute()
    return [ProjectResponse.from_domain(p) for p in projects]


@router.get("/projects/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    use_case: GetProject = Depends(get_get_project_use_case),
) -> ProjectResponse:
    """Retrieve a single project by id."""
    project = await use_case.execute(project_id)
    return ProjectResponse.from_domain(project)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID,
    get_use_case: GetProject = Depends(get_get_project_use_case),
    delete_use_case: DeleteProject = Depends(get_delete_project_use_case),
) -> None:
    """Delete a project by id. Raises 404 if it doesn't exist."""
    await get_use_case.execute(project_id)  # surfaces 404 before attempting delete
    await delete_use_case.execute(project_id)
