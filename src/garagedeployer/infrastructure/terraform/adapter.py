"""CDKTF/Terraform implementation of provisioning a project's infrastructure as code.

Rationale: CDKTF's Python API only synthesizes Terraform JSON — there is no
programmatic apply/plan/destroy runtime, so shelling out to the `terraform` CLI here
is unavoidable, unlike the Docker side where docker-py fully replaces the `docker`
CLI.

CRITICAL: `cdktf` and `cdktf_cdktf_provider_docker` spawn a Node/jsii kernel at
import time. Those imports are therefore deferred to inside
`generate_terraform_config` only — this module must remain importable (and cheap to
import) even in environments without a Node runtime, so it never breaks test
collection for the rest of `tests/infrastructure/`.
"""

import asyncio
from pathlib import Path
from uuid import UUID

from garagedeployer.domain.exceptions import (
    TerraformApplyError,
    TerraformDestroyError,
    TerraformPlanError,
    TerraformSynthesisError,
)
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service
from garagedeployer.infrastructure.docker.image_resolution import (
    is_sqlite_skip,
    resolve_static_image,
)

# Same local-registry naming convention as `LocalDockerRegistry` (default host/port),
# duplicated here (rather than depending on `LocalDockerRegistry`) so that synthesizing
# a stack never requires constructing a `DockerClient`.
_REGISTRY_HOST = "localhost"
_REGISTRY_PORT = 5000


def _repository_for(project_id: UUID, service_name: str) -> str:
    return f"{_REGISTRY_HOST}:{_REGISTRY_PORT}/{project_id}/{service_name}"


def _image_ref_for(project: Project, service: Service) -> str:
    static_image = resolve_static_image(service)
    if static_image is not None:
        return static_image
    return f"{_repository_for(project.id, service.name)}:latest"


class TerraformAdapter:
    """Synthesizes and drives a per-project CDKTF/Terraform Docker stack."""

    def __init__(
        self, output_dir: Path = Path("data/terraform"), cdktf_executable: str = "cdktf"
    ) -> None:
        self._output_dir = output_dir
        self._cdktf_executable = cdktf_executable

    def generate_terraform_config(self, project: Project) -> Path:
        """Synthesize a CDKTF stack for this project.

        Synchronous — pure synth, no CLI invocation.
        """
        try:
            from cdktf import App, TerraformStack  # deliberately lazy, see module docstring
            from cdktf_cdktf_provider_docker.container import (
                Container,
                ContainerNetworksAdvanced,
                ContainerPorts,
            )
            from cdktf_cdktf_provider_docker.image import Image
            from cdktf_cdktf_provider_docker.network import Network
            from cdktf_cdktf_provider_docker.provider import DockerProvider

            app = App(outdir=str(self._output_dir / str(project.id)))
            stack = TerraformStack(app, f"project-{project.id}")
            DockerProvider(stack, "docker")

            network = Network(
                stack,
                "network",
                name=f"gd-net-{project.id}",
                driver="bridge",
            )

            for service in project.services:
                if is_sqlite_skip(service):
                    continue

                image = Image(
                    stack,
                    f"image-{service.name}",
                    name=_image_ref_for(project, service),
                    keep_locally=True,
                )

                Container(
                    stack,
                    f"container-{service.name}",
                    name=f"gd-{project.id}-{service.name}",
                    image=image.image_id,
                    networks_advanced=[ContainerNetworksAdvanced(name=network.name)],
                    ports=[
                        ContainerPorts(internal=container_port, external=host_port)
                        for container_port, host_port in service.port_mapping.items()
                    ],
                    env=[f"{key}={value}" for key, value in service.env_vars.items()],
                )

            app.synth()
            return Path(app.outdir) / "stacks" / stack.node.id
        except Exception as exc:
            raise TerraformSynthesisError(
                f"Failed to synthesize Terraform stack for project {project.id}: {exc}"
            ) from exc

    async def apply(self, project_id: UUID) -> str:
        try:
            return await self._run_cli("apply", "--auto-approve", cwd=self._stack_dir(project_id))
        except Exception as exc:
            raise TerraformApplyError(
                f"Failed to apply Terraform stack for project {project_id}: {exc}"
            ) from exc

    async def plan(self, project_id: UUID) -> str:
        try:
            return await self._run_cli("plan", cwd=self._stack_dir(project_id))
        except Exception as exc:
            raise TerraformPlanError(
                f"Failed to plan Terraform stack for project {project_id}: {exc}"
            ) from exc

    async def destroy(self, project_id: UUID) -> str:
        try:
            return await self._run_cli(
                "destroy", "--auto-approve", cwd=self._stack_dir(project_id)
            )
        except Exception as exc:
            raise TerraformDestroyError(
                f"Failed to destroy Terraform stack for project {project_id}: {exc}"
            ) from exc

    def _stack_dir(self, project_id: UUID) -> Path:
        return self._output_dir / str(project_id) / "stacks" / f"project-{project_id}"

    async def _run_cli(self, *args: str, cwd: Path) -> str:
        """Run the terraform CLI as a subprocess inside the synthesized stack directory."""
        proc = await asyncio.create_subprocess_exec(
            "terraform",
            *args,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(stdout.decode() + stderr.decode())
        return stdout.decode()
