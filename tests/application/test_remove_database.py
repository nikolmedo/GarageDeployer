"""Unit tests for the RemoveDatabase use case."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from garagedeployer.application.use_cases.remove_database import RemoveDatabase
from garagedeployer.domain.exceptions import DatabaseNotFoundError
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType


def _project_with_database() -> tuple[Project, Service]:
    project = Project(name="demo")
    service = Service(
        name="db-postgresql", type=ServiceType.DATABASE, db_type=DatabaseType.POSTGRESQL
    )
    project.add_service(service)
    return project, service


async def test_execute_deprovisions_and_detaches_the_service() -> None:
    project, service = _project_with_database()
    repo = AsyncMock()
    repo.list_all.return_value = [project]
    provisioner = AsyncMock()
    use_case = RemoveDatabase(repo, provisioner)

    await use_case.execute(service.id)

    provisioner.deprovision.assert_awaited_once_with(service, project.id)
    assert all(s.id != service.id for s in project.services)
    repo.save.assert_awaited_once_with(project)


async def test_execute_unknown_id_raises_database_not_found() -> None:
    project, _ = _project_with_database()
    repo = AsyncMock()
    repo.list_all.return_value = [project]
    provisioner = AsyncMock()
    use_case = RemoveDatabase(repo, provisioner)

    with pytest.raises(DatabaseNotFoundError):
        await use_case.execute(uuid4())

    provisioner.deprovision.assert_not_called()
    repo.save.assert_not_called()


async def test_execute_ignores_non_database_services_with_matching_id() -> None:
    project = Project(name="demo")
    web = Service(name="web", type=ServiceType.WEB_APP, port_mapping={8000: 8000})
    project.add_service(web)
    repo = AsyncMock()
    repo.list_all.return_value = [project]
    use_case = RemoveDatabase(repo, AsyncMock())

    with pytest.raises(DatabaseNotFoundError):
        await use_case.execute(web.id)
