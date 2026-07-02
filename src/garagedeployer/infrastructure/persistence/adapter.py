"""SQLAlchemy implementation of the ProjectRepository port.

All ORM awareness (SQLAlchemy models, sessions, timezone/UUID normalization for
SQLite) is contained here. The domain layer never sees `garagedeployer.infrastructure`.
"""

from datetime import UTC
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.infrastructure.persistence.models import (
    BuildModel,
    DeploymentModel,
    GenerationModel,
    ProjectModel,
    ServiceModel,
)

_CHILD_LOAD_OPTIONS = (
    selectinload(ProjectModel.services),
    selectinload(ProjectModel.builds),
    selectinload(ProjectModel.generations),
    selectinload(ProjectModel.deployment),
)


def _service_to_model(service: Service, project_id: str) -> ServiceModel:
    return ServiceModel(
        id=str(service.id),
        project_id=project_id,
        name=service.name,
        type=service.type.value,
        db_type=service.db_type.value if service.db_type is not None else None,
        port_mapping={str(container): host for container, host in service.port_mapping.items()},
        env_vars=dict(service.env_vars),
        volumes=list(service.volumes),
        created_at=service.created_at.replace(tzinfo=None),
    )


def _service_to_domain(model: ServiceModel) -> Service:
    return Service(
        id=UUID(model.id),
        name=model.name,
        type=ServiceType(model.type),
        db_type=DatabaseType(model.db_type) if model.db_type is not None else None,
        port_mapping={int(container): host for container, host in model.port_mapping.items()},
        env_vars=dict(model.env_vars),
        volumes=list(model.volumes),
        created_at=model.created_at.replace(tzinfo=UTC),
    )


def _build_to_model(build: Build, project_id: str) -> BuildModel:
    return BuildModel(
        id=str(build.id),
        project_id=project_id,
        name=build.name,
        status=build.status.value,
        logs=list(build.logs),
        created_at=build.created_at.replace(tzinfo=None),
    )


def _build_to_domain(model: BuildModel) -> Build:
    return Build(
        id=UUID(model.id),
        project_id=UUID(model.project_id),
        name=model.name,
        status=BuildStatus(model.status),
        logs=list(model.logs),
        created_at=model.created_at.replace(tzinfo=UTC),
    )


def _generation_to_model(generation: Generation, project_id: str) -> GenerationModel:
    return GenerationModel(
        id=str(generation.id),
        project_id=project_id,
        name=generation.name,
        status=generation.status.value,
        prompt=generation.prompt,
        result_code=dict(generation.result_code),
        feedback_history=list(generation.feedback_history),
        created_at=generation.created_at.replace(tzinfo=None),
    )


def _generation_to_domain(model: GenerationModel) -> Generation:
    return Generation(
        id=UUID(model.id),
        project_id=UUID(model.project_id),
        name=model.name,
        status=GenerationStatus(model.status),
        prompt=model.prompt,
        result_code=dict(model.result_code),
        feedback_history=list(model.feedback_history),
        created_at=model.created_at.replace(tzinfo=UTC),
    )


def _deployment_to_model(deployment: Deployment, project_id: str) -> DeploymentModel:
    return DeploymentModel(
        id=str(deployment.id),
        project_id=project_id,
        name=deployment.name,
        status=deployment.status.value,
        container_refs=dict(deployment.container_refs),
        created_at=deployment.created_at.replace(tzinfo=None),
    )


def _deployment_to_domain(model: DeploymentModel) -> Deployment:
    return Deployment(
        id=UUID(model.id),
        project_id=UUID(model.project_id),
        name=model.name,
        status=DeploymentStatus(model.status),
        container_refs=dict(model.container_refs),
        created_at=model.created_at.replace(tzinfo=UTC),
    )


def _project_to_model(project: Project) -> ProjectModel:
    project_id = str(project.id)
    deployment = project.current_deployment
    return ProjectModel(
        id=project_id,
        name=project.name,
        status=project.status.value,
        created_at=project.created_at.replace(tzinfo=None),
        services=[_service_to_model(s, project_id) for s in project.services],
        builds=[_build_to_model(b, project_id) for b in project.builds],
        generations=[_generation_to_model(g, project_id) for g in project.generations],
        deployment=_deployment_to_model(deployment, project_id) if deployment is not None else None,
    )


def _project_to_domain(model: ProjectModel) -> Project:
    return Project(
        id=UUID(model.id),
        name=model.name,
        status=ProjectStatus(model.status),
        created_at=model.created_at.replace(tzinfo=UTC),
        services=[_service_to_domain(s) for s in model.services],
        builds=[_build_to_domain(b) for b in model.builds],
        generations=[_generation_to_domain(g) for g in model.generations],
        current_deployment=(
            _deployment_to_domain(model.deployment) if model.deployment is not None else None
        ),
    )


class SQLAlchemyProjectRepository(ProjectRepository):
    """SQLite-backed implementation of the ProjectRepository port via SQLAlchemy."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker

    async def save(self, project: Project) -> None:
        """Persist a project, creating or updating it.

        Upsert strategy: existing child rows (services/builds/generations/deployment)
        are cleared and re-inserted fresh from the domain object's current state. This
        is the simplest correct approach for this phase; a future phase may replace it
        with an incremental diff if write volume justifies the complexity.
        """
        project_id = str(project.id)
        async with self._sessionmaker() as session:
            try:
                result = await session.execute(
                    select(ProjectModel)
                    .options(*_CHILD_LOAD_OPTIONS)
                    .where(ProjectModel.id == project_id)
                )
                existing = result.scalar_one_or_none()

                if existing is None:
                    session.add(_project_to_model(project))
                else:
                    existing.name = project.name
                    existing.status = project.status.value
                    existing.created_at = project.created_at.replace(tzinfo=None)

                    existing.services.clear()
                    existing.builds.clear()
                    existing.generations.clear()
                    existing.deployment = None
                    await session.flush()

                    existing.services = [
                        _service_to_model(s, project_id) for s in project.services
                    ]
                    existing.builds = [_build_to_model(b, project_id) for b in project.builds]
                    existing.generations = [
                        _generation_to_model(g, project_id) for g in project.generations
                    ]
                    existing.deployment = (
                        _deployment_to_model(project.current_deployment, project_id)
                        if project.current_deployment is not None
                        else None
                    )

                await session.commit()
            except Exception:
                # Roll back the partial write so the session/connection is left clean
                # for reuse; re-raise so the caller still sees the failure.
                await session.rollback()
                raise

    async def get(self, project_id: UUID) -> Project | None:
        """Retrieve a project by id, or None if not found."""
        async with self._sessionmaker() as session:
            result = await session.execute(
                select(ProjectModel)
                .options(*_CHILD_LOAD_OPTIONS)
                .where(ProjectModel.id == str(project_id))
            )
            model = result.scalar_one_or_none()
            return _project_to_domain(model) if model is not None else None

    async def list_all(self) -> list[Project]:
        """Retrieve all projects."""
        async with self._sessionmaker() as session:
            result = await session.execute(select(ProjectModel).options(*_CHILD_LOAD_OPTIONS))
            return [_project_to_domain(model) for model in result.scalars().all()]

    async def delete(self, project_id: UUID) -> None:
        """Delete a project by id. Children are removed via cascade."""
        async with self._sessionmaker() as session:
            model = await session.get(ProjectModel, str(project_id))
            if model is not None:
                await session.delete(model)
                await session.commit()
