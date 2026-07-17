"""Routes for browsing and editing a project's persistent workspace files.

The `{file_path:path}` parameter is untrusted input: every use-case call funnels
it through the workspace adapter's `safe_join` traversal guard, which raises
`PathTraversalError` (HTTP 400) for absolute/`..`/drive-prefixed paths.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status

from garagedeployer.api.dependencies import get_manage_workspace_use_case
from garagedeployer.api.schemas import (
    FileContentResponse,
    FileEntryResponse,
    FileListResponse,
    FileWriteRequest,
    MaterializeWorkspaceRequest,
)
from garagedeployer.application.use_cases.manage_workspace import ManageWorkspace

router = APIRouter(tags=["workspace"])


@router.get("/projects/{project_id}/files", response_model=FileListResponse)
async def list_files(
    project_id: UUID,
    use_case: ManageWorkspace = Depends(get_manage_workspace_use_case),
) -> FileListResponse:
    """List every file in the project workspace ([] before materialization)."""
    entries = await use_case.list_files(project_id)
    return FileListResponse(files=[FileEntryResponse.from_domain(e) for e in entries])


@router.get("/projects/{project_id}/files/{file_path:path}", response_model=FileContentResponse)
async def read_file(
    project_id: UUID,
    file_path: str,
    use_case: ManageWorkspace = Depends(get_manage_workspace_use_case),
) -> FileContentResponse:
    """Return the text content of one workspace file."""
    content = await use_case.read_file(project_id, file_path)
    return FileContentResponse(path=file_path, content=content)


@router.put(
    "/projects/{project_id}/files/{file_path:path}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def write_file(
    project_id: UUID,
    file_path: str,
    body: FileWriteRequest,
    use_case: ManageWorkspace = Depends(get_manage_workspace_use_case),
) -> None:
    """Create or overwrite one workspace file."""
    await use_case.write_file(project_id, file_path, body.content)


@router.delete(
    "/projects/{project_id}/files/{file_path:path}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_file(
    project_id: UUID,
    file_path: str,
    use_case: ManageWorkspace = Depends(get_manage_workspace_use_case),
) -> None:
    """Delete one workspace file."""
    await use_case.delete_file(project_id, file_path)


@router.post(
    "/projects/{project_id}/workspace/materialize",
    response_model=FileListResponse,
    status_code=status.HTTP_201_CREATED,
)
async def materialize_workspace(
    project_id: UUID,
    body: MaterializeWorkspaceRequest,
    use_case: ManageWorkspace = Depends(get_manage_workspace_use_case),
) -> FileListResponse:
    """Backfill the workspace from a stored generation (older projects)."""
    entries = await use_case.materialize_generation(project_id, body.generation_id)
    return FileListResponse(files=[FileEntryResponse.from_domain(e) for e in entries])
