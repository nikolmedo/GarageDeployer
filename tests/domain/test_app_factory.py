from garagedeployer.domain.models.project import Project, ProjectStatus
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.domain.services.app_factory import AppFactory


def test_create_new_project_returns_draft_project() -> None:
    project = AppFactory.create_new_project("my-app")

    assert project.name == "my-app"
    assert project.status == ProjectStatus.DRAFT
    assert project.services == []


def test_generate_docker_compose_includes_all_services() -> None:
    project = Project(name="demo")
    project.add_service(
        Service(
            name="web",
            type=ServiceType.WEB_APP,
            port_mapping={8000: 80},
            env_vars={"DEBUG": "true"},
            volumes=["./web:/app"],
        )
    )
    project.add_service(Service(name="worker", type=ServiceType.WORKER))

    compose = AppFactory.generate_docker_compose(project)

    assert compose["version"] == "3.9"
    assert set(compose["services"].keys()) == {"web", "worker"}
    assert compose["services"]["web"]["ports"] == ["80:8000"]
    assert compose["services"]["web"]["environment"] == {"DEBUG": "true"}
    assert compose["services"]["web"]["volumes"] == ["./web:/app"]


def test_generate_env_file_includes_all_env_vars() -> None:
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP, env_vars={"A": "1"}))
    project.add_service(Service(name="api", type=ServiceType.API_BACKEND, env_vars={"B": "2"}))

    env_file = AppFactory.generate_env_file(project)

    assert env_file == "A=1\nB=2"


def test_estimate_resources_sums_known_services() -> None:
    project = Project(name="demo")
    project.add_service(Service(name="web", type=ServiceType.WEB_APP))
    project.add_service(Service(name="api", type=ServiceType.API_BACKEND))
    project.add_service(Service(name="cache", type=ServiceType.CACHE))

    resources = AppFactory.estimate_resources(project)

    assert resources == {"cpu_millicores": 500 + 250 + 100, "memory_mb": 512 + 256 + 128}
