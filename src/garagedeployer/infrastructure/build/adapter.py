"""Docker implementation of the BuildPipeline port.

Design notes:

- **Stateless lock queue.** A single `asyncio.Lock` serializes the actual build work.
  The `Build` record is created and cached (so `get_logs` works) *before* the lock is
  acquired, transitioning `QUEUED` -> `BUILDING` only once the lock is acquired. This
  makes `QUEUED` an observable, meaningful state when two builds are requested
  concurrently, without needing a dedicated queue data structure.
- **`build()` never raises.** Unlike Phase 2's `DockerContainerOrchestrator.deploy()`
  (which raises `DeploymentFailedError`), `build()` catches build/tag/push failures and
  returns a `Build` with `status=BuildStatus.FAILED` and the failure captured in
  `logs`. `BuildStatus.FAILED` is a first-class, normally-reachable return value here,
  not just a status used for later aggregation. `NoBuildableServiceError` is the one
  exception that still raises, because it's a precondition failure detected before any
  `Build` object exists.
- **In-memory build/log cache.** `get_logs` reads from a plain `dict[UUID, Build]` kept
  on the adapter instance. There is no `BuildRepository` port yet, so builds do not
  survive process restarts — a deliberate Phase-4 scoping decision, not an oversight.
- **Repository/tag contract with Phase 2.** The final image is always pushed to
  `{registry.repository_for(project.id, service.name)}:latest`, because
  `DockerContainerOrchestrator._resolve_image` (Phase 2) looks for exactly that
  reference on the next deploy. Getting this wrong means Phase 2 silently falls back
  to its own generic-Dockerfile build path instead of using this pipeline's output.
"""

import asyncio
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import docker.errors as docker_errors

from garagedeployer.domain.exceptions import (
    BuildNotFoundError,
    BuildPipelineError,
    ImagePruningError,
    NoBuildableServiceError,
)
from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.generation import Generation
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.domain.ports.build_pipeline import BuildPipeline
from garagedeployer.infrastructure.build.dockerfile_gen import (
    _DEFAULT_PORTS,
    detect_framework,
    generate_dockerfile,
)
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.docker.registry import LocalDockerRegistry

_DOCKERIGNORE = "node_modules\n.git\n__pycache__\n*.pyc\n.env\n"


def _select_target_service(project: Project) -> Service:
    """Pick the buildable service for a project (WEB_APP preferred over API_BACKEND)."""
    for wanted in (ServiceType.WEB_APP, ServiceType.API_BACKEND):
        for svc in project.services:
            if svc.type == wanted:
                return svc
    raise NoBuildableServiceError(f"Project {project.id} has no WEB_APP/API_BACKEND service")


def _container_port(service: Service, default: int) -> int:
    return next(iter(service.port_mapping), default)


def _tag_names(build_count: int, code: Generation | None) -> list[str]:
    version = f"v{build_count}"
    stamp_source = code.created_at if code is not None else datetime.now(UTC)
    timestamp = stamp_source.strftime("%Y%m%d%H%M%S")
    return ["latest", version, timestamp]


_MAX_SNIFF_BYTES = 1024 * 1024  # cap per-file reads when sniffing a build context


def _read_context_files(build_dir: Path) -> dict[str, str]:
    """Rebuild a path -> content map from a copied build context.

    Used for framework detection / Dockerfile generation on workspace builds.
    Binary or oversized files are skipped -- detection only needs manifests.
    """
    files: dict[str, str] = {}
    for path in build_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.stat().st_size > _MAX_SNIFF_BYTES:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        files[path.relative_to(build_dir).as_posix()] = content
    return files


class DockerBuildPipeline(BuildPipeline):
    """Builds generated code into a Docker image and pushes it to the local registry."""

    def __init__(
        self,
        client: DockerClient | None = None,
        registry: LocalDockerRegistry | None = None,
        builds_dir: Path = Path("data/builds"),
        keep_n_images: int = 5,
        projects_dir: Path | None = None,
    ) -> None:
        self._client = client or DockerClient()
        self._registry = registry or LocalDockerRegistry(self._client)
        self._builds_dir = builds_dir
        self._keep_n_images = keep_n_images
        # When set, builds prefer the persistent workspace at
        # {projects_dir}/{project_id} over Generation.result_code (D4): otherwise
        # user edits made in the editor would never reach deployments.
        self._projects_dir = projects_dir
        self._lock = asyncio.Lock()
        self._builds: dict[UUID, Build] = {}
        self._build_counts: dict[UUID, int] = {}

    async def build(
        self, project: Project, code: Generation | None, timeout_seconds: float | None = None
    ) -> Build:
        """Build project code into an image, tag it, push it, and prune old images.

        The build context comes from the project's persistent workspace when one
        exists (D4), otherwise from `code.result_code`. `code=None` is a
        workspace-only build (e.g. an imported project).

        Like the rest of this adapter, this never raises for a build failure (only the
        `NoBuildableServiceError` precondition raises): the returned Build carries the
        outcome via its status/logs, so `build.id` is ALWAYS available regardless of
        outcome. A timeout is one such failure -> status FAILED, not an exception.
        """
        service = _select_target_service(project)  # may raise before any Build exists

        build = Build(project_id=project.id, name=f"{project.name}-build")  # status=QUEUED
        self._builds[build.id] = build

        async def _run_build() -> None:
            build.status = BuildStatus.BUILDING
            build.append_log(f"Build {build.id} started for service '{service.name}'")
            try:
                build_dir, context_files = self._write_build_context(build, code)
                framework = detect_framework(context_files)
                port = _container_port(service, _DEFAULT_PORTS[framework])
                build.append_log(f"Detected framework: {framework.value}")

                if "Dockerfile" in context_files:
                    # An authored Dockerfile (imported repo or edited workspace)
                    # always wins over the generated one.
                    build.append_log("Using existing Dockerfile from build context")
                else:
                    dockerfile = generate_dockerfile(framework, context_files, port)
                    (build_dir / "Dockerfile").write_text(dockerfile)
                (build_dir / ".dockerignore").write_text(_DOCKERIGNORE)

                repository = self._registry.repository_for(project.id, service.name)
                labels = {
                    "garagedeployer.managed": "true",
                    "garagedeployer.project_id": str(project.id),
                    "garagedeployer.service_name": service.name,
                }
                if code is not None:
                    labels["garagedeployer.generation_id"] = str(code.id)
                image, log_lines = await self._client.build_image_with_logs(
                    path=str(build_dir), tag=f"{repository}:latest", labels=labels
                )
                for line in log_lines:
                    build.append_log(line)

                size = image.attrs.get("Size") if hasattr(image, "attrs") else None
                if size:
                    build.append_log(f"Image size: {size / (1024 * 1024):.1f} MiB")

                self._build_counts[project.id] = self._build_counts.get(project.id, 0) + 1
                tags = _tag_names(self._build_counts[project.id], code)
                for tag in tags:
                    await self._client.tag_image(image, repository, tag=tag)
                    await self._client.push_image(repository, tag)
                    build.append_log(f"Pushed {repository}:{tag}")

                try:
                    removed = await self.prune_images(project.id, keep_n=self._keep_n_images)
                    for ref in removed:
                        build.append_log(f"Pruned old image: {ref}")
                except ImagePruningError as exc:
                    build.append_log(f"Pruning skipped: {exc}")

                build.status = BuildStatus.SUCCESS
            except docker_errors.BuildError as exc:
                for chunk in exc.build_log:
                    if chunk.get("stream", "").strip():
                        build.append_log(chunk["stream"].strip())
                    elif chunk.get("error"):
                        build.append_log(chunk["error"])
                build.append_log(f"Build failed: {exc}")
                build.status = BuildStatus.FAILED
            except Exception as exc:  # noqa: BLE001 - build() must never raise
                build.append_log(f"Build failed: {exc}")
                build.status = BuildStatus.FAILED

        async with self._lock:
            # BOUNDED-WAIT timeout, NOT true cancellation. On timeout, asyncio cancels
            # the awaited `asyncio.to_thread(...)` future, but the OS thread running
            # docker-py's blocking build call may keep running in the background -- an
            # inherent Python/asyncio-with-threads limitation, not a bug. A future phase
            # could pursue real cancellation via docker-py streaming APIs or a
            # subprocess-based build with a killable PID. CancelledError (BaseException
            # on 3.12) intentionally propagates past _run_build's `except Exception` so
            # wait_for can turn it into TimeoutError below.
            try:
                if timeout_seconds is not None:
                    await asyncio.wait_for(_run_build(), timeout=timeout_seconds)
                else:
                    await _run_build()
            except TimeoutError:
                build.append_log(f"Build timed out after {timeout_seconds}s")
                build.status = BuildStatus.FAILED

        return build

    async def get_logs(self, build_id: UUID) -> list[str]:
        """Return the log lines of a previously started build (in-memory cache only)."""
        build = self._builds.get(build_id)
        if build is None:
            raise BuildNotFoundError(f"No build found with id {build_id}")
        return build.get_logs()

    async def prune_images(self, project_id: UUID, keep_n: int = 5) -> list[str]:
        """Remove all but the `keep_n` most recently created images for a project."""
        try:
            images = await self._client.list_images(
                filters={"label": f"garagedeployer.project_id={project_id}"}
            )
        except docker_errors.DockerException as exc:
            raise ImagePruningError(
                f"Failed to list images for project {project_id}: {exc}"
            ) from exc

        ordered = sorted(images, key=lambda img: img.attrs["Created"], reverse=True)
        removed: list[str] = []
        for img in ordered[keep_n:]:
            ref = img.tags[0] if img.tags else img.id
            try:
                await self._client.remove_image(img.id, force=True)
                removed.append(ref)
            except docker_errors.DockerException:
                continue
        return removed

    def _write_build_context(
        self, build: Build, code: Generation | None
    ) -> tuple[Path, dict[str, str]]:
        """Assemble the build context directory and return it with its file map.

        Prefers the persistent workspace (copied, excluding `.git/`) so user edits
        reach deployments; falls back to `code.result_code` when no workspace
        exists. Raises `BuildPipelineError` when neither source is available
        (caught by `_run_build` -> Build FAILED).
        """
        context_id = str(code.id) if code is not None else str(build.id)
        build_dir = self._builds_dir / str(build.project_id) / context_id

        workspace_dir = (
            self._projects_dir / str(build.project_id)
            if self._projects_dir is not None
            else None
        )
        if workspace_dir is not None and workspace_dir.is_dir():
            if build_dir.exists():
                shutil.rmtree(build_dir)
            shutil.copytree(
                workspace_dir, build_dir, ignore=shutil.ignore_patterns(".git")
            )
            return build_dir, _read_context_files(build_dir)

        if code is None:
            raise BuildPipelineError(
                f"Project {build.project_id} has no workspace and no generation to build from"
            )
        for rel_path, content in code.result_code.items():
            target = build_dir / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)
        return build_dir, dict(code.result_code)
