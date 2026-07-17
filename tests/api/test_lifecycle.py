"""End-to-end lifecycle test: create -> generate -> build -> deploy -> verify status.

Uses a STATEFUL fake repository (not a fresh MagicMock per call) because the flow
spans multiple sequential HTTP requests against the same project. Every use case is
a REAL instance wired against the fake repository; only the outer ports
(CodeGenerator/BuildPipeline/ContainerOrchestrator/DatabaseProvisioner) are mocked.
"""

import time
from unittest.mock import AsyncMock
from uuid import UUID

from garagedeployer.api.dependencies import (
    get_build_image_use_case,
    get_create_project_use_case,
    get_deploy_project_use_case,
    get_generate_code_use_case,
    get_get_project_use_case,
    get_monitor_project_use_case,
)
from garagedeployer.api.main import app
from garagedeployer.application.use_cases.build_image import BuildImage
from garagedeployer.application.use_cases.create_project import CreateProject
from garagedeployer.application.use_cases.deploy_project import DeployProject
from garagedeployer.application.use_cases.generate_code import GenerateCode
from garagedeployer.application.use_cases.get_project import GetProject
from garagedeployer.application.use_cases.monitor_project import MonitorProject
from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.ports.repository import ProjectRepository


class InMemoryProjectRepository(ProjectRepository):
    """A stateful, in-memory ProjectRepository fake for cross-request test flows."""

    def __init__(self) -> None:
        self._store: dict[UUID, Project] = {}

    async def save(self, project: Project) -> None:
        self._store[project.id] = project.model_copy(deep=True)

    async def get(self, project_id: UUID) -> Project | None:
        return self._store.get(project_id)

    async def list_all(self) -> list[Project]:
        return list(self._store.values())

    async def delete(self, project_id: UUID) -> None:
        self._store.pop(project_id, None)


def test_full_lifecycle_create_generate_build_deploy(client) -> None:
    repo = InMemoryProjectRepository()

    code_generator = AsyncMock()
    build_pipeline = AsyncMock()
    container_orchestrator = AsyncMock()
    database_provisioner = AsyncMock()
    secret_manager = AsyncMock()

    app.dependency_overrides[get_create_project_use_case] = lambda: CreateProject(repo)
    app.dependency_overrides[get_get_project_use_case] = lambda: GetProject(repo)
    app.dependency_overrides[get_generate_code_use_case] = lambda: GenerateCode(
        repo, code_generator
    )
    app.dependency_overrides[get_build_image_use_case] = lambda: BuildImage(repo, build_pipeline)
    app.dependency_overrides[get_deploy_project_use_case] = lambda: DeployProject(
        repo, container_orchestrator, database_provisioner, secret_manager
    )
    # MonitorProject backs the generation progress endpoint polled below.
    app.dependency_overrides[get_monitor_project_use_case] = lambda: MonitorProject(
        repo, container_orchestrator, database_provisioner
    )

    # 1. Create a project with an initial WEB_APP service (required for deployability).
    create_response = client.post(
        "/api/v1/projects",
        json={
            "name": "lifecycle-demo",
            "services": [{"name": "web", "type": "web_app", "port_mapping": {8000: 8000}}],
        },
    )
    assert create_response.status_code == 201
    project_id = create_response.json()["id"]

    # 2. Trigger a code generation (Phase 5a: 202 + background task, so poll
    # the progress endpoint until it completes). The generation id returned by
    # the 202 body is the pre-allocated id the persisted Generation ends up with.
    generation = Generation(
        project_id=UUID(project_id),
        name="gen-1",
        status=GenerationStatus.COMPLETED,
        prompt="build me a todo app",
        result_code={"main.py": "print('hi')", "Dockerfile": "FROM python:3.12"},
    )
    code_generator.generate.return_value = generation
    generate_response = client.post(
        f"/api/v1/projects/{project_id}/generations",
        json={"prompt": "build me a todo app"},
    )
    assert generate_response.status_code == 202
    body = generate_response.json()
    assert body["status"] == "running"
    generation_id = body["id"]

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        progress = client.get(
            f"/api/v1/projects/{project_id}/generations/{generation_id}/progress"
        )
        if progress.status_code == 200 and progress.json()["status"] == "complete":
            break
        time.sleep(0.02)
    else:
        raise AssertionError("generation never completed in the background")

    # 3. Trigger a build of that generation, using the REAL generation_id captured above.
    build = Build(
        project_id=UUID(project_id), name="lifecycle-demo-build", status=BuildStatus.SUCCESS
    )
    build_pipeline.build.return_value = build
    build_response = client.post(
        f"/api/v1/projects/{project_id}/builds", json={"generation_id": generation_id}
    )
    assert build_response.status_code == 201
    build_id = build_response.json()["id"]
    assert build_id == str(build.id)

    # 4. Deploy the project.
    deployment = Deployment(
        project_id=UUID(project_id),
        name="lifecycle-demo-deployment",
        status=DeploymentStatus.RUNNING,
    )
    container_orchestrator.deploy.return_value = deployment
    container_orchestrator.get_status.return_value = deployment
    deploy_response = client.post(f"/api/v1/projects/{project_id}/deploy")
    assert deploy_response.status_code == 201
    assert deploy_response.json()["status"] == "running"

    # 5. Final GET confirms the project threaded through every step and is now deployed.
    final_response = client.get(f"/api/v1/projects/{project_id}")
    assert final_response.status_code == 200
    assert final_response.json()["status"] == "deployed"
