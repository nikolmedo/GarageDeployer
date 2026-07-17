"""Routes for git operations (status/diff/commit/log) over a project workspace."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from garagedeployer.api.dependencies import get_git_operations_use_case
from garagedeployer.api.schemas import (
    CommitInfoResponse,
    CommitRequest,
    GitDiffResponse,
    GitStatusResponse,
)
from garagedeployer.application.use_cases.git_operations import GitOperations

router = APIRouter(tags=["git"])


@router.get("/projects/{project_id}/git/status", response_model=GitStatusResponse)
async def git_status(
    project_id: UUID,
    use_case: GitOperations = Depends(get_git_operations_use_case),
) -> GitStatusResponse:
    """Return the working-tree status (`initialized=False` before the first commit)."""
    return GitStatusResponse.from_domain(await use_case.status(project_id))


@router.get("/projects/{project_id}/git/diff", response_model=GitDiffResponse)
async def git_diff(
    project_id: UUID,
    path: str | None = Query(default=None),
    use_case: GitOperations = Depends(get_git_operations_use_case),
) -> GitDiffResponse:
    """Return the uncommitted unified diff, optionally scoped to one path."""
    return GitDiffResponse(diff=await use_case.diff(project_id, path))


@router.post(
    "/projects/{project_id}/git/commits",
    response_model=CommitInfoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def git_commit(
    project_id: UUID,
    body: CommitRequest,
    use_case: GitOperations = Depends(get_git_operations_use_case),
) -> CommitInfoResponse:
    """Commit workspace changes (initializes the repository on first commit)."""
    commit = await use_case.commit(project_id, body.message, body.paths)
    return CommitInfoResponse.from_domain(commit)


@router.get("/projects/{project_id}/git/commits", response_model=list[CommitInfoResponse])
async def git_log(
    project_id: UUID,
    limit: int = Query(default=50, ge=1, le=500),
    use_case: GitOperations = Depends(get_git_operations_use_case),
) -> list[CommitInfoResponse]:
    """Return recent commits, newest first ([] before the first commit)."""
    commits = await use_case.log(project_id, limit)
    return [CommitInfoResponse.from_domain(c) for c in commits]
