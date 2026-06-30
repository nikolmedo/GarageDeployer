"""ConfigGenerator: produces generic config file contents for services/projects.

Pure domain logic — no I/O, no filesystem writes, no Docker/network calls. Templates
here are deliberately generic; framework auto-detection is out of scope for this
phase and will be layered on top in a later phase.
"""

from typing import Any

from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service, ServiceType

_ROUTABLE_TYPES = {ServiceType.WEB_APP, ServiceType.API_BACKEND}


class ConfigGenerator:
    """Generates generic Dockerfile, nginx, and healthcheck configuration."""

    @staticmethod
    def generate_dockerfile(service: Service) -> str:
        """Return a generic, deterministic Dockerfile template for a service."""
        return (
            f"# Dockerfile for service: {service.name}\n"
            "FROM python:3.12-slim\n"
            "WORKDIR /app\n"
            "COPY . .\n"
            "RUN pip install --no-cache-dir -r requirements.txt\n"
            'CMD ["python", "main.py"]\n'
        )

    @staticmethod
    def generate_nginx_config(project: Project) -> str:
        """Return an nginx config with one location block per routable service."""
        blocks = []
        for svc in project.services:
            if svc.type not in _ROUTABLE_TYPES:
                continue
            for container_port, host_port in svc.port_mapping.items():
                blocks.append(
                    f"    location /{svc.name}/ {{\n"
                    f"        proxy_pass http://127.0.0.1:{host_port};\n"
                    f"        # container_port: {container_port}\n"
                    "    }\n"
                )
        body = "".join(blocks)
        return f"server {{\n    listen 80;\n\n{body}}}\n"

    @staticmethod
    def generate_healthcheck(service: Service) -> dict[str, Any]:
        """Return a docker-compose-shaped healthcheck stanza for a service."""
        return {
            "test": ["CMD", "curl", "-f", "http://localhost/health"],
            "interval": "30s",
            "timeout": "3s",
            "retries": 3,
        }
