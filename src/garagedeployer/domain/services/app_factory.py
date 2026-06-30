"""AppFactory: creates projects and derives deployment artifacts from them.

Pure domain logic — no I/O, no filesystem writes, no Docker/network calls. Output
strings/dicts here are later consumed by infrastructure adapters that actually
write files or call Docker.
"""

from typing import Any

from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import ServiceType

_RESOURCE_COSTS: dict[ServiceType, dict[str, int]] = {
    ServiceType.WEB_APP: {"cpu": 500, "mem": 512},
    ServiceType.API_BACKEND: {"cpu": 250, "mem": 256},
    ServiceType.DATABASE: {"cpu": 250, "mem": 256},
    ServiceType.CACHE: {"cpu": 100, "mem": 128},
    ServiceType.WORKER: {"cpu": 250, "mem": 256},
}


class AppFactory:
    """Creates new projects and derives deployment configuration from them."""

    @staticmethod
    def create_new_project(name: str) -> Project:
        """Create a brand-new project in DRAFT status with no services."""
        return Project(name=name)

    @staticmethod
    def generate_docker_compose(project: Project) -> dict[str, Any]:
        """Build a docker-compose-shaped dict describing the project's services."""
        return {
            "version": "3.9",
            "services": {
                svc.name: {
                    "ports": [
                        f"{host}:{container}" for container, host in svc.port_mapping.items()
                    ],
                    "environment": svc.env_vars,
                    "volumes": svc.volumes,
                }
                for svc in project.services
            },
        }

    @staticmethod
    def generate_env_file(project: Project) -> str:
        """Build a newline-joined KEY=value env file from all services' env vars."""
        lines = [
            f"{key}={value}"
            for svc in project.services
            for key, value in svc.env_vars.items()
        ]
        return "\n".join(lines)

    @staticmethod
    def estimate_resources(project: Project) -> dict[str, int]:
        """Sum estimated CPU/memory needs across all services in the project."""
        cpu_millicores = 0
        memory_mb = 0
        for svc in project.services:
            cost = _RESOURCE_COSTS[svc.type]
            cpu_millicores += cost["cpu"]
            memory_mb += cost["mem"]
        return {"cpu_millicores": cpu_millicores, "memory_mb": memory_mb}
