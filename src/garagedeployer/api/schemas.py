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
    """Request body to trigger a build of a specific generation."""

    generation_id: UUID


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
