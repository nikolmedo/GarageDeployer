from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.domain.services.config_generator import ConfigGenerator


def test_generate_dockerfile_returns_non_empty_string() -> None:
    service = Service(name="web", type=ServiceType.WEB_APP)

    dockerfile = ConfigGenerator.generate_dockerfile(service)

    assert dockerfile
    assert "web" in dockerfile


def test_generate_nginx_config_includes_routes_only_for_web_and_api() -> None:
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP, port_mapping={8000: 80}))
    project.add_service(
        Service(name="api", type=ServiceType.API_BACKEND, port_mapping={5000: 5001})
    )
    project.add_service(Service(name="worker", type=ServiceType.WORKER))

    config = ConfigGenerator.generate_nginx_config(project)

    assert "/web/" in config
    assert "/api/" in config
    assert "/worker/" not in config


def test_generate_healthcheck_returns_compose_shaped_dict() -> None:
    service = Service(name="web", type=ServiceType.WEB_APP)

    healthcheck = ConfigGenerator.generate_healthcheck(service)

    assert healthcheck["test"] == ["CMD", "curl", "-f", "http://localhost/health"]
    assert healthcheck["interval"] == "30s"
    assert healthcheck["timeout"] == "3s"
    assert healthcheck["retries"] == 3
