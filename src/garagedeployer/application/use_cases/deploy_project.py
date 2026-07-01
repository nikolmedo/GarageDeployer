"""Use case: deploy a project's application tier, provisioning its databases first."""

from uuid import UUID

from garagedeployer.domain.exceptions import DeploymentOrchestrationError, ProjectNotFoundError
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus
from garagedeployer.domain.models.project import ProjectStatus
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.secret_manager import SecretManager


class DeployProject:
    """Deploys a project's application tier, provisioning its databases first.

    Databases live outside the lifecycle of a `Deployment`: they are provisioned and
    health-checked independently by `DatabaseProvisioner` and are NEVER passed to
    `ContainerOrchestrator.deploy()`. Only app-tier services (WEB_APP/API_BACKEND/
    WORKER/CACHE) ever reach `deploy()`, so `Deployment.container_refs` never contains
    a database container -- and a redeploy (which always force-recreates app
    containers) never tears down an already-running, already-provisioned database.
    """

    def __init__(
        self,
        project_repository: ProjectRepository,
        container_orchestrator: ContainerOrchestrator,
        database_provisioner: DatabaseProvisioner,
        secret_manager: SecretManager,
    ) -> None:
        self._project_repository = project_repository
        self._container_orchestrator = container_orchestrator
        self._database_provisioner = database_provisioner
        self._secret_manager = secret_manager

    async def execute(self, project_id: UUID) -> Deployment:
        """Provision the project's databases, then deploy its application tier."""
        project = await self._project_repository.get(project_id)
        if project is None:
            raise ProjectNotFoundError(f"No project found with id {project_id}")

        project.validate_deployable()

        original_services = list(project.services)
        db_stubs = [s for s in original_services if s.type == ServiceType.DATABASE]

        try:
            provisioned_dbs: list[Service] = []
            for stub in db_stubs:
                assert stub.db_type is not None
                provisioned = await self._database_provisioner.provision(
                    stub.db_type.value, project.id
                )
                provisioned_dbs.append(provisioned)

            # Inject connection strings into every non-database service's env vars so
            # app containers can actually reach their databases.
            app_services = [s for s in original_services if s.type != ServiceType.DATABASE]
            for db_service in provisioned_dbs:
                assert db_service.db_type is not None
                connection_string = await self._database_provisioner.get_connection_string(
                    db_service.id
                )
                env_var_name = f"{db_service.db_type.value.upper()}_URL"
                for app_service in app_services:
                    app_service.env_vars[env_var_name] = connection_string

            # Rebuild the project's services list for app-tier deploy, excluding
            # databases entirely -- deploy() must never see DATABASE-typed services.
            project.services = app_services

            deployment = await self._container_orchestrator.deploy(project)

            status = await self._container_orchestrator.get_status(deployment.id)
            if status.status != DeploymentStatus.RUNNING:
                raise DeploymentOrchestrationError(
                    f"Deployment {deployment.id} did not reach a running state"
                )

            project.current_deployment = deployment
            project.transition_to(ProjectStatus.DEPLOYED)
            await self._project_repository.save(project)
            return deployment

        except Exception as exc:
            project.services = original_services  # discard any partial/new DB stubs
            try:
                project.transition_to(ProjectStatus.FAILED)
            except Exception:
                pass  # best-effort; if already FAILED or transition invalid, ignore
            await self._project_repository.save(project)
            if isinstance(exc, DeploymentOrchestrationError):
                raise
            raise DeploymentOrchestrationError(
                f"Failed to deploy project {project_id}: {exc}"
            ) from exc
