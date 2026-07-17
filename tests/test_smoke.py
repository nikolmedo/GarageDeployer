"""End-to-end smoke tests (Phase 8).

Extends the create->generate->build->deploy flow from tests/api/test_lifecycle.py
along two extra dimensions:
  (a) auth OFF is a true no-op: the whole lifecycle passes with no credentials;
  (b) auth ON: unauthenticated requests get 401, and the same flow succeeds with a
      correct Bearer header;
plus a static guard that no logger.* call interpolates a secret.
"""

import re
import time
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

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
from garagedeployer.config import Settings, get_settings
from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.ports.repository import ProjectRepository


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


class _InMemoryRepo(ProjectRepository):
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


def _wire_use_cases() -> None:
    repo = _InMemoryRepo()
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
    # MonitorProject backs the generation progress endpoint polled in _run_lifecycle.
    app.dependency_overrides[get_monitor_project_use_case] = lambda: MonitorProject(
        repo, container_orchestrator, database_provisioner
    )
    return code_generator, build_pipeline, container_orchestrator


def _run_lifecycle(client: TestClient, headers: dict[str, str]) -> None:
    code_generator, build_pipeline, container_orchestrator = _wire_use_cases()

    create = client.post(
        "/api/v1/projects",
        json={
            "name": "smoke-demo",
            "services": [{"name": "web", "type": "web_app", "port_mapping": {8000: 8000}}],
        },
        headers=headers,
    )
    assert create.status_code == 201, create.text
    project_id = create.json()["id"]

    generation = Generation(
        project_id=UUID(project_id),
        name="gen-1",
        status=GenerationStatus.COMPLETED,
        prompt="build me a todo app",
        result_code={"main.py": "print('hi')", "Dockerfile": "FROM python:3.12"},
    )
    code_generator.generate.return_value = generation
    gen = client.post(
        f"/api/v1/projects/{project_id}/generations",
        json={"prompt": "build me a todo app"},
        headers=headers,
    )
    assert gen.status_code == 202
    generation_id = gen.json()["id"]

    # Phase 5a: generation runs in the background -- poll progress to completion.
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        progress = client.get(
            f"/api/v1/projects/{project_id}/generations/{generation_id}/progress",
            headers=headers,
        )
        if progress.status_code == 200 and progress.json()["status"] == "complete":
            break
        time.sleep(0.02)
    else:
        raise AssertionError("generation never completed in the background")

    build = Build(project_id=UUID(project_id), name="smoke-demo-build", status=BuildStatus.SUCCESS)
    build_pipeline.build.return_value = build
    build_resp = client.post(
        f"/api/v1/projects/{project_id}/builds",
        json={"generation_id": generation_id},
        headers=headers,
    )
    assert build_resp.status_code == 201

    deployment = Deployment(
        project_id=UUID(project_id), name="smoke-demo-deployment", status=DeploymentStatus.RUNNING
    )
    container_orchestrator.deploy.return_value = deployment
    container_orchestrator.get_status.return_value = deployment
    deploy = client.post(f"/api/v1/projects/{project_id}/deploy", headers=headers)
    assert deploy.status_code == 201
    assert deploy.json()["status"] == "running"

    final = client.get(f"/api/v1/projects/{project_id}", headers=headers)
    assert final.status_code == 200
    assert final.json()["status"] == "deployed"


def test_lifecycle_with_auth_off(client) -> None:
    """Regression proof: auth-off is a true no-op; the full flow needs no header."""
    _run_lifecycle(client, headers={})


def test_lifecycle_with_auth_on(client) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(api_key="smokekey")

    # Unauthenticated request is rejected before we even wire the flow.
    _wire_use_cases()
    denied = client.post(
        "/api/v1/projects", json={"name": "x", "services": []}
    )
    assert denied.status_code == 401

    _run_lifecycle(client, headers={"Authorization": "Bearer smokekey"})


def test_package_version_matches_pyproject() -> None:
    """Static guard: __version__ must stay in sync with pyproject.toml.

    The release workflow tags releases from pyproject.toml while the update
    checker compares GitHub tags against __version__ -- if they drift, every
    install reports a phantom update (or misses a real one).
    """
    import tomllib

    from garagedeployer import __version__

    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    with pyproject.open("rb") as fh:
        declared = tomllib.load(fh)["project"]["version"]
    assert __version__ == declared


def test_no_logger_call_interpolates_a_secret() -> None:
    """Static guard: no logger.* call may reference password/secret_key/connection_string."""
    src_root = Path(__file__).resolve().parent.parent / "src" / "garagedeployer"
    sensitive = re.compile(
        r"logger\.\w+\([^)]*\b(password|secret_key|connection_string|api_key)\b",
        re.IGNORECASE | re.DOTALL,
    )
    offenders: list[str] = []
    for path in src_root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for match in sensitive.finditer(text):
            line_no = text[: match.start()].count("\n") + 1
            offenders.append(f"{path}:{line_no}")
    assert not offenders, f"logger call(s) may leak a secret: {offenders}"
