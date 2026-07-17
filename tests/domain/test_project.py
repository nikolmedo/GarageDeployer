import pytest

from garagedeployer.domain.exceptions import (
    DuplicateDatabaseTypeError,
    InvalidStatusTransitionError,
    ProjectNotDeployableError,
    ServiceNotFoundError,
)
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType


def _web_app_service(name: str = "web") -> Service:
    return Service(name=name, type=ServiceType.WEB_APP)


def _db_service(name: str, db_type: DatabaseType) -> Service:
    return Service(name=name, type=ServiceType.DATABASE, db_type=db_type)


def test_add_service_succeeds() -> None:
    project = Project(name="demo")
    service = _web_app_service()

    project.add_service(service)

    assert project.services == [service]


def test_add_service_raises_on_duplicate_db_type() -> None:
    project = Project(name="demo")
    project.add_service(_db_service("db1", DatabaseType.POSTGRESQL))

    with pytest.raises(DuplicateDatabaseTypeError):
        project.add_service(_db_service("db2", DatabaseType.POSTGRESQL))


def test_add_service_succeeds_with_different_db_types() -> None:
    project = Project(name="demo")
    project.add_service(_db_service("db1", DatabaseType.POSTGRESQL))
    project.add_service(_db_service("db2", DatabaseType.REDIS))

    assert len(project.services) == 2


def test_remove_service_succeeds() -> None:
    project = Project(name="demo")
    service = _web_app_service()
    project.add_service(service)

    project.remove_service(service.id)

    assert project.services == []


def test_remove_service_raises_when_not_found() -> None:
    project = Project(name="demo")

    with pytest.raises(ServiceNotFoundError):
        project.remove_service(_web_app_service().id)


def test_is_deployable_false_without_web_app() -> None:
    project = Project(name="demo")
    project.add_service(_db_service("db", DatabaseType.POSTGRESQL))

    assert project.is_deployable() is False


def test_validate_deployable_raises_without_web_app() -> None:
    project = Project(name="demo")

    with pytest.raises(ProjectNotDeployableError):
        project.validate_deployable()


def test_is_deployable_true_with_web_app() -> None:
    project = Project(name="demo")
    project.add_service(_web_app_service())

    assert project.is_deployable() is True


def test_validate_deployable_passes_with_web_app() -> None:
    project = Project(name="demo")
    project.add_service(_web_app_service())

    project.validate_deployable()


def test_transition_to_valid_succeeds() -> None:
    project = Project(name="demo")

    project.transition_to(ProjectStatus.GENERATING)

    assert project.status == ProjectStatus.GENERATING


def test_transition_to_invalid_raises() -> None:
    project = Project(name="demo")

    with pytest.raises(InvalidStatusTransitionError):
        project.transition_to(ProjectStatus.DEPLOYED)


def test_transition_draft_to_building_succeeds() -> None:
    """Imported projects (git clone, no generation) build straight from DRAFT."""
    project = Project(name="demo")

    project.transition_to(ProjectStatus.BUILDING)

    assert project.status == ProjectStatus.BUILDING


def test_mark_for_deployment_succeeds_when_deployable() -> None:
    project = Project(name="demo")
    project.add_service(_web_app_service())
    project.transition_to(ProjectStatus.GENERATING)

    project.mark_for_deployment()

    assert project.status == ProjectStatus.BUILDING


def test_mark_for_deployment_raises_when_not_deployable() -> None:
    project = Project(name="demo")
    project.transition_to(ProjectStatus.GENERATING)

    with pytest.raises(ProjectNotDeployableError):
        project.mark_for_deployment()
