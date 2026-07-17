"""Dependency-injection wiring for the API layer.

Two layers:

- **Port-level providers** build concrete infrastructure adapters from `Settings`.
  These are the only place in the codebase where infrastructure adapters are
  constructed and wired to `Settings`.
- **Use-case providers** build application-layer use cases from port-level
  providers only -- never directly from `Settings` or infrastructure classes.
  This is what lets `api/routes/**` depend exclusively on use cases.
"""

from functools import lru_cache

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from garagedeployer.application.use_cases.add_database import AddDatabase
from garagedeployer.application.use_cases.build_image import BuildImage
from garagedeployer.application.use_cases.create_project import CreateProject
from garagedeployer.application.use_cases.delete_project import DeleteProject
from garagedeployer.application.use_cases.deploy_project import DeployProject
from garagedeployer.application.use_cases.generate_code import GenerateCode
from garagedeployer.application.use_cases.get_project import GetProject
from garagedeployer.application.use_cases.git_operations import GitOperations
from garagedeployer.application.use_cases.import_project import ImportProject
from garagedeployer.application.use_cases.list_projects import ListProjects
from garagedeployer.application.use_cases.manage_workspace import ManageWorkspace
from garagedeployer.application.use_cases.monitor_project import MonitorProject
from garagedeployer.application.use_cases.remove_database import RemoveDatabase
from garagedeployer.application.use_cases.stop_deployment import StopDeployment
from garagedeployer.config import Settings, get_settings
from garagedeployer.domain.ports.build_pipeline import BuildPipeline
from garagedeployer.domain.ports.code_generator import CodeGenerator
from garagedeployer.domain.ports.db_provisioner import DatabaseProvisioner
from garagedeployer.domain.ports.orchestrator import ContainerOrchestrator
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.secret_manager import SecretManager
from garagedeployer.domain.ports.version_control import VersionControl
from garagedeployer.domain.ports.workspace import Workspace
from garagedeployer.infrastructure.build.adapter import DockerBuildPipeline
from garagedeployer.infrastructure.database.provisioner import DockerDatabaseProvisioner
from garagedeployer.infrastructure.docker.adapter import DockerContainerOrchestrator
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.docker.registry import LocalDockerRegistry
from garagedeployer.infrastructure.git.adapter import SubprocessGit
from garagedeployer.infrastructure.llm.adapter import CodeGeneratorAdapter
from garagedeployer.infrastructure.llm.progress import GenerationProgressTracker
from garagedeployer.infrastructure.llm.providers.anthropic import AnthropicProvider
from garagedeployer.infrastructure.llm.providers.base import LLMProvider
from garagedeployer.infrastructure.llm.providers.openai_compat import OpenAICompatProvider
from garagedeployer.infrastructure.persistence.adapter import SQLAlchemyProjectRepository
from garagedeployer.infrastructure.persistence.database import get_engine
from garagedeployer.infrastructure.persistence.database import (
    get_sessionmaker as _get_persistence_sessionmaker,
)
from garagedeployer.infrastructure.secrets.manager import DockerSecretManager, derive_fernet_key
from garagedeployer.infrastructure.workspace.adapter import LocalWorkspace

# --- Layer 1: port-level providers -----------------------------------------------


@lru_cache
def get_docker_client() -> DockerClient:
    """Return a process-wide singleton `DockerClient`."""
    return DockerClient()


@lru_cache
def _cached_engine(database_url: str) -> AsyncEngine:
    return get_engine(database_url)


def get_sessionmaker(
    settings: Settings = Depends(get_settings),
) -> async_sessionmaker[AsyncSession]:
    """Return a sessionmaker bound to a cached engine for the configured database URL."""
    return _get_persistence_sessionmaker(_cached_engine(settings.database_url))


def get_project_repository(
    sessionmaker: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ProjectRepository:
    return SQLAlchemyProjectRepository(sessionmaker)


@lru_cache
def _cached_registry(host: str, port: int) -> LocalDockerRegistry:
    # `Settings` is not hashable (it's a mutable pydantic model), so this caches on
    # the two primitive fields it's actually built from rather than on `Settings`
    # itself -- mirrors `_cached_engine` above.
    return LocalDockerRegistry(get_docker_client(), host=host, port=port)


def get_registry(settings: Settings = Depends(get_settings)) -> LocalDockerRegistry:
    return _cached_registry(settings.registry_host, settings.registry_port)


def get_container_orchestrator(
    settings: Settings = Depends(get_settings),
) -> ContainerOrchestrator:
    return DockerContainerOrchestrator(
        get_docker_client(),
        get_registry(settings),
        settings.builds_dir,
        memory_limit=settings.container_memory_limit,
        cpu_limit=settings.container_cpu_limit,
    )


def get_build_pipeline(settings: Settings = Depends(get_settings)) -> BuildPipeline:
    return DockerBuildPipeline(
        get_docker_client(),
        get_registry(settings),
        settings.builds_dir,
        projects_dir=settings.projects_dir,
    )


def get_workspace(settings: Settings = Depends(get_settings)) -> Workspace:
    return LocalWorkspace(settings.projects_dir)


def get_version_control() -> VersionControl:
    return SubprocessGit()


@lru_cache
def get_generation_progress_tracker() -> GenerationProgressTracker:
    """Return the process-wide singleton tracking background generations."""
    return GenerationProgressTracker()


def get_secret_manager(settings: Settings = Depends(get_settings)) -> SecretManager:
    if not settings.secret_key:
        raise RuntimeError("secret_key must be configured (GARAGEDEPLOYER_SECRET_KEY)")
    fernet_key = derive_fernet_key(settings.secret_key)
    return DockerSecretManager(fernet_key, settings.secrets_file)


def get_db_provisioner(
    settings: Settings = Depends(get_settings),
    secret_manager: SecretManager = Depends(get_secret_manager),
) -> DatabaseProvisioner:
    return DockerDatabaseProvisioner(
        secret_manager,
        get_docker_client(),
        settings.databases_dir,
        settings.db_health_check_retries,
        settings.db_health_check_timeout_seconds,
        memory_limit=settings.container_memory_limit,
        cpu_limit=settings.container_cpu_limit,
    )


def get_code_generator(settings: Settings = Depends(get_settings)) -> CodeGenerator:
    providers: list[LLMProvider] = []
    if settings.llm_provider == "anthropic" and settings.anthropic_api_key:
        providers.append(
            AnthropicProvider(
                settings.anthropic_api_key,
                settings.llm_model,
                max_retries=settings.llm_max_retries,
                base_delay_seconds=settings.llm_retry_base_delay_seconds,
            )
        )
    if settings.openai_compat_base_url and settings.openai_compat_model:
        providers.append(
            OpenAICompatProvider(
                settings.openai_compat_base_url,
                settings.openai_compat_api_key,
                settings.openai_compat_model,
                max_retries=settings.llm_max_retries,
                base_delay_seconds=settings.llm_retry_base_delay_seconds,
            )
        )
    if not providers:
        raise RuntimeError(
            "No LLM provider configured (set anthropic_api_key or "
            "openai_compat_base_url/model)"
        )
    return CodeGeneratorAdapter(providers, settings.llm_max_output_tokens)


# --- Layer 2: use-case providers ---------------------------------------------------


def get_create_project_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
) -> CreateProject:
    return CreateProject(repo)


def get_get_project_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
) -> GetProject:
    return GetProject(repo)


def get_list_projects_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
) -> ListProjects:
    return ListProjects(repo)


def get_delete_project_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    orchestrator: ContainerOrchestrator = Depends(get_container_orchestrator),
    provisioner: DatabaseProvisioner = Depends(get_db_provisioner),
) -> DeleteProject:
    return DeleteProject(repo, orchestrator, provisioner)


def get_generate_code_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    generator: CodeGenerator = Depends(get_code_generator),
    settings: Settings = Depends(get_settings),
    workspace: Workspace = Depends(get_workspace),
    version_control: VersionControl = Depends(get_version_control),
) -> GenerateCode:
    return GenerateCode(
        repo,
        generator,
        timeout_seconds=settings.generation_timeout_seconds,
        workspace=workspace,
        version_control=version_control,
    )


def get_manage_workspace_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    workspace: Workspace = Depends(get_workspace),
) -> ManageWorkspace:
    return ManageWorkspace(repo, workspace)


def get_git_operations_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    workspace: Workspace = Depends(get_workspace),
    version_control: VersionControl = Depends(get_version_control),
) -> GitOperations:
    return GitOperations(repo, workspace, version_control)


def get_import_project_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    workspace: Workspace = Depends(get_workspace),
    version_control: VersionControl = Depends(get_version_control),
) -> ImportProject:
    return ImportProject(repo, workspace, version_control)


def get_build_image_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    pipeline: BuildPipeline = Depends(get_build_pipeline),
    settings: Settings = Depends(get_settings),
) -> BuildImage:
    return BuildImage(repo, pipeline, timeout_seconds=settings.build_timeout_seconds)


def get_add_database_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    provisioner: DatabaseProvisioner = Depends(get_db_provisioner),
) -> AddDatabase:
    return AddDatabase(repo, provisioner)


def get_remove_database_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    provisioner: DatabaseProvisioner = Depends(get_db_provisioner),
) -> RemoveDatabase:
    return RemoveDatabase(repo, provisioner)


def get_deploy_project_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    orchestrator: ContainerOrchestrator = Depends(get_container_orchestrator),
    provisioner: DatabaseProvisioner = Depends(get_db_provisioner),
    secrets: SecretManager = Depends(get_secret_manager),
) -> DeployProject:
    return DeployProject(repo, orchestrator, provisioner, secrets)


def get_stop_deployment_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    orchestrator: ContainerOrchestrator = Depends(get_container_orchestrator),
) -> StopDeployment:
    return StopDeployment(repo, orchestrator)


def get_monitor_project_use_case(
    repo: ProjectRepository = Depends(get_project_repository),
    orchestrator: ContainerOrchestrator = Depends(get_container_orchestrator),
    provisioner: DatabaseProvisioner = Depends(get_db_provisioner),
) -> MonitorProject:
    return MonitorProject(repo, orchestrator, provisioner)
