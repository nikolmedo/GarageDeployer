"""Unit tests for DockerBuildPipeline and the smart Dockerfile generator.

`DockerClient` is mocked entirely via `MagicMock(spec=DockerClient)` -- docker-py
auto-detects the async methods on the spec and produces `AsyncMock`s for them, so
`await`-ing calls just works. Real domain models (`Project`/`Service`/`Generation`)
are used directly since they carry no I/O. `LocalDockerRegistry` is used *for real*
(not mocked) wherever the exact `{host}:{port}/{project_id}/{service_name}` naming
contract with Phase 2's `DockerContainerOrchestrator` matters, since it does pure
string formatting and never touches the network itself.
"""

import asyncio
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import docker.errors as docker_errors
import pytest

from garagedeployer.domain.exceptions import BuildNotFoundError, NoBuildableServiceError
from garagedeployer.domain.models.build import BuildStatus
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType
from garagedeployer.infrastructure.build.adapter import DockerBuildPipeline, _tag_names
from garagedeployer.infrastructure.build.dockerfile_gen import (
    Framework,
    detect_framework,
    generate_dockerfile,
)
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.docker.registry import LocalDockerRegistry


def _make_project(*services: Service, name: str = "demo") -> Project:
    project = Project(name=name)
    for service in services:
        project.add_service(service)
    return project


def _web_service(name: str = "web", port_mapping: dict[int, int] | None = None) -> Service:
    return Service(name=name, type=ServiceType.WEB_APP, port_mapping=port_mapping or {8000: 80})


def _api_service(name: str = "api", port_mapping: dict[int, int] | None = None) -> Service:
    return Service(
        name=name, type=ServiceType.API_BACKEND, port_mapping=port_mapping or {8000: 80}
    )


def _db_service(name: str = "db") -> Service:
    return Service(name=name, type=ServiceType.DATABASE, db_type=DatabaseType.POSTGRESQL)


def _generation(project_id: object, result_code: dict[str, str], name: str = "gen") -> Generation:
    return Generation(
        project_id=project_id,  # type: ignore[arg-type]
        name=name,
        prompt="build me a thing",
        result_code=result_code,
    )


def _mock_client() -> MagicMock:
    client = MagicMock(spec=DockerClient)
    client.list_images.return_value = []
    return client


def _pipeline(
    client: MagicMock, tmp_path: Path, registry: LocalDockerRegistry | None = None
) -> DockerBuildPipeline:
    return DockerBuildPipeline(
        client=client, registry=registry or LocalDockerRegistry(client), builds_dir=tmp_path
    )


def _fake_built_image(size: int = 123456, tags: list[str] | None = None) -> MagicMock:
    return MagicMock(attrs={"Size": size}, tags=tags or ["some:tag"])


# --- Framework detection -----------------------------------------------------------


@pytest.mark.parametrize(
    ("result_code", "expected"),
    [
        ({"go.mod": "module demo\n"}, Framework.GO),
        ({"package.json": '{"dependencies": {"next": "14.0.0"}}'}, Framework.NODE),
        ({"package.json": "{}"}, Framework.NODE),
        (
            {"requirements.txt": "fastapi\n", "main.py": "app = FastAPI()"},
            Framework.PYTHON,
        ),
        (
            {"requirements.txt": "flask\n", "app.py": "app = Flask(__name__)"},
            Framework.PYTHON,
        ),
        ({"index.html": "<html></html>"}, Framework.STATIC),
    ],
)
def test_detect_framework(result_code: dict[str, str], expected: Framework) -> None:
    assert detect_framework(result_code) == expected


def test_generate_dockerfile_for_nextjs_includes_build_and_start_commands() -> None:
    result_code = {"package.json": '{"dependencies": {"next": "14.0.0"}}'}
    dockerfile = generate_dockerfile(Framework.NODE, result_code, 3000)

    assert "npm run build" in dockerfile
    assert '"npm", "start"' in dockerfile


def test_generate_dockerfile_for_generic_node_uses_default_start_command() -> None:
    dockerfile = generate_dockerfile(Framework.NODE, {"package.json": "{}"}, 3000)

    assert '"node", "index.js"' in dockerfile
    assert "npm run build" not in dockerfile


def test_generate_dockerfile_for_fastapi_uses_uvicorn_cmd() -> None:
    result_code = {"requirements.txt": "fastapi\n", "main.py": "app = FastAPI()"}
    dockerfile = generate_dockerfile(Framework.PYTHON, result_code, 8000)

    assert "uvicorn" in dockerfile
    assert "main:app" in dockerfile


def test_generate_dockerfile_for_flask_uses_gunicorn_cmd() -> None:
    result_code = {"requirements.txt": "flask\n", "app.py": "app = Flask(__name__)"}
    dockerfile = generate_dockerfile(Framework.PYTHON, result_code, 8000)

    assert "gunicorn" in dockerfile
    assert "app:app" in dockerfile


# --- Dockerfile structure: multi-stage / non-root / single HEALTHCHECK / ordering ---


@pytest.mark.parametrize(
    ("framework", "result_code", "manifest_copy_snippet"),
    [
        (Framework.NODE, {"package.json": "{}"}, "COPY package.json"),
        (
            Framework.PYTHON,
            {"requirements.txt": "fastapi\n", "main.py": "app = FastAPI()"},
            "COPY requirements.txt",
        ),
        (Framework.GO, {"go.mod": "module demo\n"}, "COPY go.mod"),
    ],
)
def test_dockerfile_is_multistage_nonroot_single_healthcheck_cache_friendly(
    framework: Framework, result_code: dict[str, str], manifest_copy_snippet: str
) -> None:
    dockerfile = generate_dockerfile(framework, result_code, 8000)

    from_as_lines = [
        line for line in dockerfile.splitlines() if line.startswith("FROM") and " AS " in line
    ]
    assert len(from_as_lines) >= 2, "expected at least two multi-stage FROM ... AS lines"

    user_lines = [line for line in dockerfile.splitlines() if line.startswith("USER")]
    assert user_lines, "expected a USER instruction"
    assert all(line.strip() != "USER root" for line in user_lines)

    assert dockerfile.count("HEALTHCHECK") == 1

    assert dockerfile.index(manifest_copy_snippet) < dockerfile.index("COPY . .")


def test_static_dockerfile_is_single_stage_nginx_unprivileged() -> None:
    # STATIC uses a deliberately simple single-stage template (no FROM ... AS, no USER
    # instruction needed since nginx-unprivileged already runs as non-root).
    dockerfile = generate_dockerfile(Framework.STATIC, {"index.html": "<html></html>"}, 8080)

    assert "nginxinc/nginx-unprivileged" in dockerfile
    assert dockerfile.count("HEALTHCHECK") == 1
    assert "EXPOSE 8080" in dockerfile


def test_port_propagates_to_expose_healthcheck_and_cmd() -> None:
    result_code = {"requirements.txt": "fastapi\n", "main.py": "app = FastAPI()"}
    dockerfile = generate_dockerfile(Framework.PYTHON, result_code, 9000)

    assert "EXPOSE 9000" in dockerfile
    assert "localhost:9000" in dockerfile
    assert '"--port", "9000"' in dockerfile


# --- DockerBuildPipeline.build() ----------------------------------------------------


async def test_build_success_returns_build_with_success_status_and_pushes_latest_tag(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    registry = LocalDockerRegistry(client, host="localhost", port=5000)
    pipeline = _pipeline(client, tmp_path, registry=registry)

    image = _fake_built_image()
    client.build_image_with_logs.return_value = (image, ["Step 1/5 ...", "Step 5/5 ..."])

    project = _make_project(_web_service())
    generation = _generation(project.id, {"package.json": "{}"})

    build = await pipeline.build(project, generation)

    assert build.status == BuildStatus.SUCCESS
    assert "Step 1/5 ..." in build.logs
    assert "Step 5/5 ..." in build.logs
    assert client.tag_image.await_count == 3
    assert client.push_image.await_count == 3

    expected_repository = f"localhost:5000/{project.id}/web"
    client.push_image.assert_any_await(expected_repository, "latest")


async def test_build_uses_service_port_mapping_in_generated_dockerfile(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    client.build_image_with_logs.return_value = (_fake_built_image(), ["ok"])

    project = _make_project(_web_service(port_mapping={9000: 9000}))
    generation = _generation(
        project.id, {"requirements.txt": "fastapi\n", "main.py": "app = FastAPI()"}
    )

    build = await pipeline.build(project, generation)

    dockerfile_path = tmp_path / str(project.id) / str(generation.id) / "Dockerfile"
    dockerfile = dockerfile_path.read_text()

    assert build.status == BuildStatus.SUCCESS
    assert "EXPOSE 9000" in dockerfile
    assert '"--port", "9000"' in dockerfile


async def test_build_failure_captures_build_error_log_and_returns_failed_status(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    client.build_image_with_logs.side_effect = docker_errors.BuildError(
        "boom", build_log=[{"stream": "Step 1/3 ..."}, {"error": "compile failed"}]
    )

    project = _make_project(_web_service())
    generation = _generation(project.id, {"package.json": "{}"})

    build = await pipeline.build(project, generation)

    assert build.status == BuildStatus.FAILED
    assert "Step 1/3 ..." in build.logs
    assert "compile failed" in build.logs


async def test_build_raises_no_buildable_service_error_when_no_web_app_or_api_backend(
    tmp_path: Path,
) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    project = _make_project(_db_service())
    generation = _generation(project.id, {"package.json": "{}"})

    with pytest.raises(NoBuildableServiceError):
        await pipeline.build(project, generation)


async def test_build_selects_api_backend_when_no_web_app_present(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    client.build_image_with_logs.return_value = (_fake_built_image(), ["ok"])

    project = _make_project(_db_service(), _api_service())
    generation = _generation(project.id, {"package.json": "{}"})

    build = await pipeline.build(project, generation)

    assert build.status == BuildStatus.SUCCESS
    assert any("api" in line for line in build.logs)


# --- build() timeout ----------------------------------------------------------------


async def test_build_with_generous_timeout_completes_normally(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    client.build_image_with_logs.return_value = (_fake_built_image(), ["ok"])

    project = _make_project(_web_service())
    generation = _generation(project.id, {"package.json": "{}"})

    build = await pipeline.build(project, generation, timeout_seconds=30.0)

    assert build.status == BuildStatus.SUCCESS


async def test_build_times_out_returns_failed_build_with_id_preserved(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)

    async def _hang(*_args: object, **_kwargs: object) -> tuple[MagicMock, list[str]]:
        await asyncio.sleep(5)
        return _fake_built_image(), ["ok"]

    client.build_image_with_logs.side_effect = _hang

    project = _make_project(_web_service())
    generation = _generation(project.id, {"package.json": "{}"})

    build = await pipeline.build(project, generation, timeout_seconds=0.05)

    # Critically: a Build is RETURNED (never raised), with a valid id preserved.
    assert build.id is not None
    assert build.status == BuildStatus.FAILED
    assert any("timed out" in line.lower() for line in build.logs)


# --- get_logs -------------------------------------------------------------------


async def test_get_logs_returns_same_lines_after_build(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    client.build_image_with_logs.return_value = (_fake_built_image(), ["line-a"])

    project = _make_project(_web_service())
    generation = _generation(project.id, {"package.json": "{}"})

    build = await pipeline.build(project, generation)
    logs = await pipeline.get_logs(build.id)

    assert logs == build.get_logs()
    assert "line-a" in logs


async def test_get_logs_raises_build_not_found_for_unknown_id(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)

    with pytest.raises(BuildNotFoundError):
        await pipeline.get_logs(uuid4())


# --- Tagging ----------------------------------------------------------------------


def test_tag_names_include_latest_versioned_and_timestamped_formats() -> None:
    generation = Generation(project_id=uuid4(), name="gen", prompt="x", result_code={})

    tags = _tag_names(3, generation)

    assert tags[0] == "latest"
    assert "v3" in tags
    timestamp_tag = tags[2]
    datetime.strptime(timestamp_tag, "%Y%m%d%H%M%S")  # raises ValueError if unparseable


# --- Pruning ------------------------------------------------------------------------


async def test_prune_images_removes_all_but_n_most_recent(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    project_id = uuid4()

    images = []
    for i in range(8):
        img = MagicMock()
        img.attrs = {"Created": f"2024-01-{i + 1:02d}T00:00:00Z"}
        img.tags = [f"repo:tag-{i}"]
        img.id = f"sha256:{i}"
        images.append(img)
    client.list_images.return_value = images

    removed = await pipeline.prune_images(project_id, keep_n=5)

    assert client.remove_image.await_count == 3
    oldest_three = images[:3]  # earliest "Created" dates
    for img in oldest_three:
        client.remove_image.assert_any_await(img.id, force=True)
    assert set(removed) == {img.tags[0] for img in oldest_three}


# --- Concurrency --------------------------------------------------------------------


async def test_concurrent_builds_are_serialized_by_the_lock(tmp_path: Path) -> None:
    client = _mock_client()
    pipeline = _pipeline(client, tmp_path)
    order: list[str] = []

    async def _fake_build_with_logs(
        *_args: object, **_kwargs: object
    ) -> tuple[MagicMock, list[str]]:
        order.append("start")
        await asyncio.sleep(0)
        order.append("end")
        return _fake_built_image(), ["log"]

    client.build_image_with_logs.side_effect = _fake_build_with_logs

    project = _make_project(_web_service())
    gen1 = _generation(project.id, {"package.json": "{}"}, name="gen1")
    gen2 = _generation(project.id, {"package.json": "{}"}, name="gen2")

    await asyncio.gather(pipeline.build(project, gen1), pipeline.build(project, gen2))

    assert order == ["start", "end", "start", "end"]
