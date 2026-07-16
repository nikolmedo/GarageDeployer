"""Tests for /api/v1/projects/{project_id}/generations routes."""

from unittest.mock import AsyncMock
from uuid import uuid4

from garagedeployer.api.dependencies import (
    get_generate_code_use_case,
    get_monitor_project_use_case,
)
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import GenerationNotFoundError, ProjectNotFoundError
from garagedeployer.domain.models.generation import Generation, GenerationStatus


def _make_generation(project_id) -> Generation:
    return Generation(
        project_id=project_id,
        name="gen-1",
        status=GenerationStatus.COMPLETED,
        prompt="build me a todo app",
        result_code={"main.py": "print('hi')"},
    )


def test_create_generation_returns_201(client) -> None:
    project_id = uuid4()
    generation = _make_generation(project_id)
    use_case = AsyncMock()
    use_case.execute.return_value = generation
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case

    response = client.post(
        f"/api/v1/projects/{project_id}/generations",
        json={"prompt": "build me a todo app", "app_type": "web_app", "services": []},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == str(generation.id)
    assert body["files"] == ["main.py"]
    use_case.execute.assert_awaited_once()


def test_create_generation_malformed_body_returns_422(client) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case

    # Missing required "prompt" field.
    response = client.post(f"/api/v1/projects/{project_id}/generations", json={})

    assert response.status_code == 422
    use_case.execute.assert_not_awaited()


def test_iterate_generation_returns_200(client) -> None:
    project_id = uuid4()
    generation = _make_generation(project_id)
    use_case = AsyncMock()
    use_case.iterate.return_value = generation
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case

    response = client.post(
        f"/api/v1/projects/{project_id}/generations/{generation.id}/iterate",
        json={"feedback": "make it prettier"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(generation.id)


def test_iterate_generation_unknown_returns_404(client) -> None:
    project_id = uuid4()
    generation_id = uuid4()
    use_case = AsyncMock()
    use_case.iterate.side_effect = GenerationNotFoundError(
        f"No generation {generation_id} found in project {project_id}"
    )
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case

    response = client.post(
        f"/api/v1/projects/{project_id}/generations/{generation_id}/iterate",
        json={"feedback": "make it prettier"},
    )

    assert response.status_code == 404


def test_get_generation_returns_200(client) -> None:
    project_id = uuid4()
    generation = _make_generation(project_id)
    use_case = AsyncMock()
    use_case.get_generation.return_value = generation
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/generations/{generation.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(generation.id)


def test_get_generation_unknown_returns_404(client) -> None:
    project_id = uuid4()
    generation_id = uuid4()
    use_case = AsyncMock()
    use_case.get_generation.side_effect = GenerationNotFoundError(
        f"No generation {generation_id} found in project {project_id}"
    )
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/generations/{generation_id}")

    assert response.status_code == 404


def test_list_generations_returns_all(client) -> None:
    project_id = uuid4()
    generations = [
        Generation(
            project_id=project_id,
            name=f"gen-{i}",
            status=GenerationStatus.COMPLETED,
            prompt="a todo app",
            result_code={"main.py": "print('hi')"},
        )
        for i in range(2)
    ]
    use_case = AsyncMock()
    use_case.list_generations.return_value = generations
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/generations")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 2
    assert body[0]["files"] == ["main.py"]
    use_case.list_generations.assert_awaited_once_with(project_id)


def test_list_generations_empty_project_returns_empty_list(client) -> None:
    use_case = AsyncMock()
    use_case.list_generations.return_value = []
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{uuid4()}/generations")

    assert response.status_code == 200
    assert response.json() == []


def test_list_generations_unknown_project_returns_404(client) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    use_case.list_generations.side_effect = ProjectNotFoundError(
        f"No project found with id {project_id}"
    )
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/projects/{project_id}/generations")

    assert response.status_code == 404
