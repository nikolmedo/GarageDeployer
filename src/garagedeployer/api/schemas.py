"""HTTP-boundary Pydantic models.

Deliberately separate from the domain models in `domain/models/**`: these describe
the wire format of the REST API (request bodies, response bodies) and are free to
diverge from the domain's internal representation without coupling the two.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType
from garagedeployer.domain.models.vcs import CommitInfo, FileChange, RepoStatus
from garagedeployer.domain.models.workspace import FileEntry


class ServiceCreate(BaseModel):
    """Request body describing a service to attach to a project."""

    name: str
    type: ServiceType = ServiceType.WEB_APP
    db_type: DatabaseType | None = None
    port_mapping: dict[int, int] = Field(default_factory=dict)
    env_vars: dict[str, str] = Field(default_factory=dict)
    volumes: list[str] = Field(default_factory=list)


class ServiceResponse(BaseModel):
    """Response body describing a service."""

    id: UUID
    name: str
    type: ServiceType
    db_type: DatabaseType | None
    port_mapping: dict[int, int]
    env_vars: dict[str, str]

    @classmethod
    def from_domain(cls, s: Service) -> "ServiceResponse":
        return cls(
            id=s.id,
            name=s.name,
            type=s.type,
            db_type=s.db_type,
            port_mapping=s.port_mapping,
            env_vars=s.env_vars,
        )


class ProjectResponse(BaseModel):
    """Response body describing a project."""

    id: UUID
    name: str
    status: ProjectStatus
    created_at: datetime
    services: list[ServiceResponse]

    @classmethod
    def from_domain(cls, p: Project) -> "ProjectResponse":
        return cls(
            id=p.id,
            name=p.name,
            status=p.status,
            created_at=p.created_at,
            services=[ServiceResponse.from_domain(s) for s in p.services],
        )


class CreateProjectRequest(BaseModel):
    """Request body to create a new project."""

    name: str
    services: list[ServiceCreate] = Field(default_factory=list)


class GenerationResponse(BaseModel):
    """Response body describing a code generation."""

    id: UUID
    project_id: UUID
    name: str
    status: GenerationStatus
    prompt: str
    files: list[str]
    feedback_history: list[str]
    created_at: datetime

    @classmethod
    def from_domain(cls, g: Generation) -> "GenerationResponse":
        return cls(
            id=g.id,
            project_id=g.project_id,
            name=g.name,
            status=g.status,
            prompt=g.prompt,
            files=list(g.result_code.keys()),
            feedback_history=g.feedback_history,
            created_at=g.created_at,
        )


class GenerateRequest(BaseModel):
    """Request body to trigger a new code generation."""

    prompt: str
    app_type: str = "web_app"
    services: list[str] = Field(default_factory=list)


class IterateRequest(BaseModel):
    """Request body to iterate on an existing generation with feedback."""

    feedback: str


class BuildResponse(BaseModel):
    """Response body describing a build."""

    id: UUID
    project_id: UUID
    name: str
    status: BuildStatus
    logs: list[str]
    created_at: datetime

    @classmethod
    def from_domain(cls, b: Build) -> "BuildResponse":
        return cls(
            id=b.id,
            project_id=b.project_id,
            name=b.name,
            status=b.status,
            logs=b.logs,
            created_at=b.created_at,
        )


class BuildRequest(BaseModel):
    """Request body to trigger a build.

    `generation_id=None` (or an empty body) requests a workspace-only build --
    used by imported projects, which have a workspace but no Generation.
    """

    generation_id: UUID | None = None


class DeploymentResponse(BaseModel):
    """Response body describing a deployment."""

    id: UUID
    project_id: UUID
    name: str
    status: DeploymentStatus
    container_refs: dict[str, str]
    created_at: datetime

    @classmethod
    def from_domain(cls, d: Deployment) -> "DeploymentResponse":
        return cls(
            id=d.id,
            project_id=d.project_id,
            name=d.name,
            status=d.status,
            container_refs=d.container_refs,
            created_at=d.created_at,
        )


class ProvisionDatabaseRequest(BaseModel):
    """Request body to provision a database for a project."""

    db_type: str


class ConnectionStringResponse(BaseModel):
    """Response body carrying a database connection string."""

    connection_string: str


# --- Workspace (file browsing/editing) ----------------------------------------------


class FileEntryResponse(BaseModel):
    """Response body describing one workspace file."""

    path: str
    size: int

    @classmethod
    def from_domain(cls, entry: FileEntry) -> "FileEntryResponse":
        return cls(path=entry.path, size=entry.size)


class FileListResponse(BaseModel):
    """Response body listing every file in a project workspace."""

    files: list[FileEntryResponse]


class FileContentResponse(BaseModel):
    """Response body carrying the text content of one workspace file."""

    path: str
    content: str


class FileWriteRequest(BaseModel):
    """Request body to create or overwrite one workspace file."""

    content: str


class MaterializeWorkspaceRequest(BaseModel):
    """Request body to backfill a workspace from a stored generation."""

    generation_id: UUID


# --- Git ----------------------------------------------------------------------------


class FileChangeResponse(BaseModel):
    """Response body describing one changed path in the working tree."""

    path: str
    state: str

    @classmethod
    def from_domain(cls, change: FileChange) -> "FileChangeResponse":
        return cls(path=change.path, state=change.state)


class GitStatusResponse(BaseModel):
    """Response body describing a project repository's working-tree status."""

    initialized: bool
    branch: str | None
    clean: bool
    changes: list[FileChangeResponse]

    @classmethod
    def from_domain(cls, status: RepoStatus) -> "GitStatusResponse":
        return cls(
            initialized=status.initialized,
            branch=status.branch,
            clean=status.clean,
            changes=[FileChangeResponse.from_domain(c) for c in status.changes],
        )


class GitDiffResponse(BaseModel):
    """Response body carrying a unified diff of uncommitted changes."""

    diff: str


class CommitRequest(BaseModel):
    """Request body to commit workspace changes (all paths when `paths` is None)."""

    message: str
    paths: list[str] | None = None


class CommitInfoResponse(BaseModel):
    """Response body describing one commit."""

    sha: str
    message: str
    author: str
    timestamp: datetime

    @classmethod
    def from_domain(cls, commit: CommitInfo) -> "CommitInfoResponse":
        return cls(
            sha=commit.sha,
            message=commit.message,
            author=commit.author,
            timestamp=commit.timestamp,
        )


# --- Import from git ----------------------------------------------------------------


class ImportProjectRequest(BaseModel):
    """Request body to import an existing git repository as a new project."""

    name: str
    git_url: str


# --- Background generation (Phase 5a) ------------------------------------------------


class GenerationStartedResponse(BaseModel):
    """202 response body: the generation was accepted and runs in the background."""

    id: UUID
    status: str = "running"


class GenerationProgressResponse(BaseModel):
    """Response body describing a background generation's progress.

    `files_so_far` lists the paths already produced; contents stream over the
    companion WebSocket (`.../stream`).
    """

    status: str  # running | complete | failed
    files_so_far: list[str] = Field(default_factory=list)
    error: str | None = None
