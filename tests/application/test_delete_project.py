"""Unit tests for the DeleteProject use case (cascade cleanup semantics)."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from garagedeployer.application.use_cases.delete_project import DeleteProject
from garagedeployer.domain.exceptions import ProjectNotFoundError
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType


def _project_with_services() -> Project:
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP, port_mapping={8000: 80}))
    project.add_service(
        Service(name="db-postgresql", type=ServiceType.DATABASE, db_type=DatabaseType.POSTGRESQL)
    )
    project.add_service(
        Service(name="db-redis", type=ServiceType.DATABASE, db_type=DatabaseType.REDIS)
    )
    return project


def _use_case(project: Project | None) -> tuple[DeleteProject, AsyncMock, AsyncMock, AsyncMock]:
    repo, orchestrator, provisioner = AsyncMock(), AsyncMock(), AsyncMock()
    repo.get.return_value = project
    return DeleteProject(repo, orchestrator, provisioner), repo, orchestrator, provisioner


async def test_execute_deprovisions_databases_tears_down_and_deletes() -> None:
    project = _project_with_services()
    use_case, repo, orchestrator, provisioner = _use_case(project)

    await use_case.execute(project.id)

    # Only the two DATABASE services are deprovisioned; the web app is not.
    assert provisioner.deprovision.await_count == 2
    deprovisioned = {call.args[0].name for call in provisioner.deprovision.await_args_list}
    assert deprovisioned == {"db-postgresql", "db-redis"}
    orchestrator.teardown_project.assert_awaited_once_with(project.id)
    repo.delete.assert_awaited_once_with(project.id)


async def test_execute_deletes_row_even_when_docker_cleanup_fails() -> None:
    project = _project_with_services()
    use_case, repo, orchestrator, provisioner = _use_case(project)
    provisioner.deprovision.side_effect = RuntimeError("docker daemon down")
    orchestrator.teardown_project.side_effect = RuntimeError("docker daemon down")

    await use_case.execute(project.id)  # must not raise

    repo.delete.assert_awaited_once_with(project.id)


async def test_execute_unknown_project_raises_not_found() -> None:
    use_case, repo, orchestrator, provisioner = _use_case(None)

    with pytest.raises(ProjectNotFoundError):
        await use_case.execute(uuid4())

    provisioner.deprovision.assert_not_called()
    orchestrator.teardown_project.assert_not_called()
    repo.delete.assert_not_called()


async def test_execute_project_without_databases_still_tears_down() -> None:
    project = Project(name="empty")
    use_case, repo, orchestrator, provisioner = _use_case(project)

    await use_case.execute(project.id)

    provisioner.deprovision.assert_not_called()
    orchestrator.teardown_project.assert_awaited_once_with(project.id)
    repo.delete.assert_awaited_once_with(project.id)
