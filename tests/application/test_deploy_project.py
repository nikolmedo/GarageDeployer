"""Unit tests for the DeployProject use case.

All four ports are mocked via `MagicMock(spec=...)` -- their abstract methods are all
`async def`s, so the mock auto-detects this and produces `AsyncMock`s, letting
`await`/`assert_awaited*` work directly. `Project`/`Service`/`Deployment` are real
domain models built directly since they carry no I/O.
"""

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from garagedeployer.application.use_cases.deploy_project import DeployProject
from garagedeployer.domain.exceptions import (
    DatabaseHealthCheckError,
    DeploymentOrchestrationError,
    ProjectNotDeployableError,
    ProjectNotFoundError,
)
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus
from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.secret_manager import SecretManager


def _mock_repository() -> MagicMock:
    return MagicMock(spec=ProjectRepository)


def _mock_orchestrator() -> MagicMock:
    return MagicMock(spec=ContainerOrchestrator)


def _mock_provisioner() -> MagicMock:
    return MagicMock(spec=DatabaseProvisioner)


def _mock_secret_manager() -> MagicMock:
    return MagicMock(spec=SecretManager)


def _building_project(*services: Service) -> Project:
    # Construct directly with status=BUILDING, bypassing transition_to -- Pydantic
    # model construction doesn't enforce the _ALLOWED_TRANSITIONS graph.
    return Project(name="demo", status=ProjectStatus.BUILDING, services=list(services))


def _web_service() -> Service:
    return Service(name="web", type=ServiceType.WEB_APP, port_mapping={8000: 80})


def _db_service(db_type: DatabaseType = DatabaseType.POSTGRESQL) -> Service:
    return Service(name="db", type=ServiceType.DATABASE, db_type=db_type)


def _use_case(
    repository: MagicMock,
    orchestrator: MagicMock,
    provisioner: MagicMock,
    secret_manager: MagicMock,
) -> DeployProject:
    return DeployProject(
        project_repository=repository,
        container_orchestrator=orchestrator,
        database_provisioner=provisioner,
        secret_manager=secret_manager,
    )


async def test_execute_happy_path_provisions_db_before_deploying_and_returns_deployment() -> None:
    web = _web_service()
    db_stub = _db_service()
    project = _building_project(web, db_stub)

    repository = _mock_repository()
    repository.get.return_value = project

    provisioned_db = Service(
        id=db_stub.id,
        name="db-postgresql",
        type=ServiceType.DATABASE,
        db_type=DatabaseType.POSTGRESQL,
    )
    call_order: list[str] = []

    provisioner = _mock_provisioner()

    async def _provision_side_effect(db_type: str, project_id: object) -> Service:
        call_order.append("provision")
        return provisioned_db

    provisioner.provision.side_effect = _provision_side_effect
    provisioner.get_connection_string.return_value = "postgresql://user:pass@host:5432/db"

    deployment = Deployment(
        project_id=project.id,
        name="demo-deployment",
        status=DeploymentStatus.RUNNING,
        container_refs={"web": "c1"},
    )
    orchestrator = _mock_orchestrator()

    async def _deploy_side_effect(deployed_project: Project) -> Deployment:
        call_order.append("deploy")
        return deployment

    orchestrator.deploy.side_effect = _deploy_side_effect
    orchestrator.get_status.return_value = deployment

    use_case = _use_case(repository, orchestrator, provisioner, _mock_secret_manager())

    result = await use_case.execute(project.id)

    assert result == deployment
    assert call_order == ["provision", "deploy"]
    provisioner.provision.assert_awaited_once_with("postgresql", project.id)

    deployed_project = orchestrator.deploy.await_args.args[0]
    assert all(s.type != ServiceType.DATABASE for s in deployed_project.services)

    saved_project = repository.save.await_args.args[0]
    assert saved_project.status == ProjectStatus.DEPLOYED


async def test_execute_injects_database_url_into_app_service_env_vars() -> None:
    web = _web_service()
    db_stub = _db_service()
    project = _building_project(web, db_stub)

    repository = _mock_repository()
    repository.get.return_value = project

    provisioned_db = Service(
        id=db_stub.id,
        name="db-postgresql",
        type=ServiceType.DATABASE,
        db_type=DatabaseType.POSTGRESQL,
    )
    provisioner = _mock_provisioner()
    provisioner.provision.return_value = provisioned_db
    provisioner.get_connection_string.return_value = "postgresql://user:pass@host:5432/db"

    deployment = Deployment(project_id=project.id, name="demo-deployment")
    orchestrator = _mock_orchestrator()
    orchestrator.deploy.return_value = deployment
    orchestrator.get_status.return_value = deployment.model_copy(
        update={"status": DeploymentStatus.RUNNING}
    )

    use_case = _use_case(repository, orchestrator, provisioner, _mock_secret_manager())

    await use_case.execute(project.id)

    deployed_project = orchestrator.deploy.await_args.args[0]
    web_service_passed = next(s for s in deployed_project.services if s.name == "web")
    assert web_service_passed.env_vars["POSTGRESQL_URL"] == "postgresql://user:pass@host:5432/db"


async def test_execute_raises_project_not_found_when_repository_returns_none() -> None:
    repository = _mock_repository()
    repository.get.return_value = None
    orchestrator = _mock_orchestrator()
    provisioner = _mock_provisioner()

    use_case = _use_case(repository, orchestrator, provisioner, _mock_secret_manager())

    with pytest.raises(ProjectNotFoundError):
        await use_case.execute(uuid4())

    orchestrator.deploy.assert_not_called()
    provisioner.provision.assert_not_called()


async def test_execute_raises_when_project_not_deployable() -> None:
    project = _building_project()  # no WEB_APP service
    repository = _mock_repository()
    repository.get.return_value = project
    orchestrator = _mock_orchestrator()
    provisioner = _mock_provisioner()

    use_case = _use_case(repository, orchestrator, provisioner, _mock_secret_manager())

    with pytest.raises(ProjectNotDeployableError):
        await use_case.execute(project.id)

    provisioner.provision.assert_not_called()


async def test_execute_db_provisioning_failure_prevents_deploy_and_marks_failed() -> None:
    web = _web_service()
    db_stub = _db_service()
    project = _building_project(web, db_stub)
    original_service_ids = [s.id for s in project.services]

    repository = _mock_repository()
    repository.get.return_value = project

    provisioner = _mock_provisioner()
    provisioner.provision.side_effect = DatabaseHealthCheckError("boom")

    orchestrator = _mock_orchestrator()

    use_case = _use_case(repository, orchestrator, provisioner, _mock_secret_manager())

    with pytest.raises(DeploymentOrchestrationError):
        await use_case.execute(project.id)

    orchestrator.deploy.assert_not_called()
    saved_project = repository.save.await_args.args[0]
    assert saved_project.status == ProjectStatus.FAILED
    assert [s.id for s in saved_project.services] == original_service_ids


async def test_execute_deploy_failure_marks_project_failed_and_saves() -> None:
    web = _web_service()
    project = _building_project(web)

    repository = _mock_repository()
    repository.get.return_value = project

    provisioner = _mock_provisioner()
    orchestrator = _mock_orchestrator()
    orchestrator.deploy.side_effect = RuntimeError("deploy exploded")

    use_case = _use_case(repository, orchestrator, provisioner, _mock_secret_manager())

    with pytest.raises(DeploymentOrchestrationError):
        await use_case.execute(project.id)

    saved_project = repository.save.await_args.args[0]
    assert saved_project.status == ProjectStatus.FAILED
