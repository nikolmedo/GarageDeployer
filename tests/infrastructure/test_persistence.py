from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from garagedeployer.domain.models.build import Build
from garagedeployer.domain.models.deployment import Deployment
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.infrastructure.persistence.adapter import SQLAlchemyProjectRepository
from garagedeployer.infrastructure.persistence.database import (
    get_engine,
    get_sessionmaker,
    init_db,
)


@pytest.fixture
async def repository(tmp_path: Path) -> AsyncGenerator[SQLAlchemyProjectRepository]:
    database_url = f"sqlite+aiosqlite:///{tmp_path}/test.db"
    engine = get_engine(database_url)
    await init_db(engine)
    sessionmaker = get_sessionmaker(engine)
    yield SQLAlchemyProjectRepository(sessionmaker)
    await engine.dispose()


async def test_save_and_get_round_trip_returns_equivalent_project(
    repository: SQLAlchemyProjectRepository,
) -> None:
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP, port_mapping={8000: 80}))

    await repository.save(project)
    fetched = await repository.get(project.id)

    assert fetched is not None
    assert fetched.id == project.id
    assert fetched.name == project.name
    assert fetched.status == project.status
    assert fetched.created_at == project.created_at
    assert len(fetched.services) == 1
    assert fetched.services[0].id == project.services[0].id
    assert fetched.services[0].name == project.services[0].name
    assert fetched.services[0].type == project.services[0].type
    assert fetched.services[0].port_mapping == project.services[0].port_mapping


async def test_get_returns_none_for_unknown_id(repository: SQLAlchemyProjectRepository) -> None:
    project = Project(name="demo")

    fetched = await repository.get(project.id)

    assert fetched is None


async def test_list_all_returns_all_saved_projects(
    repository: SQLAlchemyProjectRepository,
) -> None:
    project_a = Project(name="a")
    project_b = Project(name="b")

    await repository.save(project_a)
    await repository.save(project_b)
    projects = await repository.list_all()

    assert {p.id for p in projects} == {project_a.id, project_b.id}


async def test_save_persists_nested_services_builds_generations_and_deployment(
    repository: SQLAlchemyProjectRepository,
) -> None:
    project = Project(name="demo")
    service = Service(name="web", type=ServiceType.WEB_APP)
    project.add_service(service)
    build = Build(project_id=project.id, name="build-1")
    build.append_log("compiling")
    project.builds.append(build)
    generation = Generation(project_id=project.id, name="gen-1", prompt="build a todo app")
    generation.record_feedback("add dark mode")
    project.generations.append(generation)
    deployment = Deployment(
        project_id=project.id, name="deploy-1", container_refs={"web": "container-1"}
    )
    project.current_deployment = deployment

    await repository.save(project)
    fetched = await repository.get(project.id)

    assert fetched is not None
    assert len(fetched.services) == 1
    assert fetched.services[0].name == "web"
    assert len(fetched.builds) == 1
    assert fetched.builds[0].logs == ["compiling"]
    assert len(fetched.generations) == 1
    assert fetched.generations[0].prompt == "build a todo app"
    assert fetched.generations[0].feedback_history == ["add dark mode"]
    assert fetched.current_deployment is not None
    assert fetched.current_deployment.container_refs == {"web": "container-1"}


async def test_save_upserts_existing_project(repository: SQLAlchemyProjectRepository) -> None:
    project = Project(name="demo")
    await repository.save(project)

    project.transition_to(ProjectStatus.GENERATING)
    project.add_service(Service(name="web", type=ServiceType.WEB_APP))
    await repository.save(project)

    fetched = await repository.get(project.id)
    all_projects = await repository.list_all()

    assert fetched is not None
    assert fetched.status == ProjectStatus.GENERATING
    assert len(fetched.services) == 1
    assert len([p for p in all_projects if p.id == project.id]) == 1


async def test_delete_removes_project_and_cascades_children(
    repository: SQLAlchemyProjectRepository,
) -> None:
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP))
    await repository.save(project)

    await repository.delete(project.id)
    fetched = await repository.get(project.id)

    assert fetched is None
