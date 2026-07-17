"""Tests for /api/v1/projects/{project_id}/generations routes (Phase 5a: background)."""

import time
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from garagedeployer.api.dependencies import (
    get_generate_code_use_case,
    get_generation_progress_tracker,
    get_get_project_use_case,
    get_monitor_project_use_case,
)
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import GenerationNotFoundError, ProjectNotFoundError
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.models.project import Project
from garagedeployer.infrastructure.llm.progress import GenerationProgressTracker

_TERMINAL = {"complete", "failed"}


def _make_generation(project_id) -> Generation:
    return Generation(
        project_id=project_id,
        name="gen-1",
        status=GenerationStatus.COMPLETED,
        prompt="build me a todo app",
        result_code={"main.py": "print('hi')"},
    )


def _override_project_exists() -> AsyncMock:
    get_project = AsyncMock()
    get_project.execute.return_value = Project(name="demo")
    app.dependency_overrides[get_get_project_use_case] = lambda: get_project
    return get_project


def _override_tracker() -> GenerationProgressTracker:
    tracker = GenerationProgressTracker()
    app.dependency_overrides[get_generation_progress_tracker] = lambda: tracker
    return tracker


def _override_monitor() -> AsyncMock:
    monitor = AsyncMock()
    app.dependency_overrides[get_monitor_project_use_case] = lambda: monitor
    return monitor


def _wait_for_terminal_progress(client, project_id, generation_id, timeout: float = 5.0) -> dict:
    """Poll the progress endpoint until the background task reaches a terminal state."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(
            f"/api/v1/projects/{project_id}/generations/{generation_id}/progress"
        )
        if response.status_code == 200 and response.json()["status"] in _TERMINAL:
            return response.json()
        time.sleep(0.02)
    raise AssertionError("background generation never reached a terminal state")


# --- POST .../generations: 202 + background execution --------------------------------


def test_create_generation_returns_202_running(client) -> None:
    project_id = uuid4()
    generation = _make_generation(project_id)
    use_case = AsyncMock()
    use_case.execute.return_value = generation
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case
    _override_project_exists()
    _override_tracker()
    _override_monitor()

    response = client.post(
        f"/api/v1/projects/{project_id}/generations",
        json={"prompt": "build me a todo app", "app_type": "web_app", "services": []},
    )

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "running"
    generation_id = UUID(body["id"])

    progress = _wait_for_terminal_progress(client, project_id, generation_id)
    assert progress == {
        "status": "complete",
        "files_so_far": ["main.py"],
        "error": None,
    }
    use_case.execute.assert_awaited_once()
    assert use_case.execute.await_args.kwargs["generation_id"] == generation_id


def test_create_generation_unknown_project_returns_404(client) -> None:
    use_case = AsyncMock()
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case
    get_project = AsyncMock()
    get_project.execute.side_effect = ProjectNotFoundError("nope")
    app.dependency_overrides[get_get_project_use_case] = lambda: get_project
    _override_tracker()

    response = client.post(
        f"/api/v1/projects/{uuid4()}/generations", json={"prompt": "a thing"}
    )

    assert response.status_code == 404
    use_case.execute.assert_not_awaited()


def test_create_generation_malformed_body_returns_422(client) -> None:
    use_case = AsyncMock()
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case
    _override_project_exists()
    _override_tracker()

    # Missing required "prompt" field.
    response = client.post(f"/api/v1/projects/{uuid4()}/generations", json={})

    assert response.status_code == 422
    use_case.execute.assert_not_awaited()


def test_failed_background_generation_reports_failed_progress(client) -> None:
    project_id = uuid4()
    use_case = AsyncMock()
    use_case.execute.side_effect = RuntimeError("LLM exploded")
    app.dependency_overrides[get_generate_code_use_case] = lambda: use_case
    _override_project_exists()
    _override_tracker()
    _override_monitor()

    response = client.post(
        f"/api/v1/projects/{project_id}/generations", json={"prompt": "a thing"}
    )

    assert response.status_code == 202
    generation_id = UUID(response.json()["id"])
    progress = _wait_for_terminal_progress(client, project_id, generation_id)
    assert progress["status"] == "failed"
    assert "LLM exploded" in progress["error"]


# --- GET .../progress: tracker fallback to the persisted generation ------------------


def test_progress_falls_back_to_persisted_generation(client) -> None:
    project_id = uuid4()
    generation = _make_generation(project_id)
    _override_tracker()  # empty tracker: simulates a restarted process
    monitor = _override_monitor()
    monitor.get_generation.return_value = generation

    response = client.get(
        f"/api/v1/projects/{project_id}/generations/{generation.id}/progress"
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "complete",
        "files_so_far": ["main.py"],
        "error": None,
    }


def test_progress_unknown_generation_returns_404(client) -> None:
    _override_tracker()
    monitor = _override_monitor()
    monitor.get_generation.side_effect = GenerationNotFoundError("nope")

    response = client.get(
        f"/api/v1/projects/{uuid4()}/generations/{uuid4()}/progress"
    )

    assert response.status_code == 404


# --- WS .../stream: file frames then a terminal frame --------------------------------


def test_stream_emits_file_frames_then_complete(client) -> None:
    project_id, generation_id = uuid4(), uuid4()
    tracker = _override_tracker()
    _override_monitor()
    tracker.start(generation_id)
    tracker.emit_file(generation_id, "main.py", "print('hi')")
    tracker.emit_file(generation_id, "app/util.py", "x = 1")
    tracker.complete(generation_id)

    with client.websocket_connect(
        f"/api/v1/projects/{project_id}/generations/{generation_id}/stream"
    ) as websocket:
        assert websocket.receive_json() == {
            "event": "file",
            "path": "main.py",
            "content": "print('hi')",
        }
        assert websocket.receive_json() == {
            "event": "file",
            "path": "app/util.py",
            "content": "x = 1",
        }
        assert websocket.receive_json() == {"event": "complete"}


def test_stream_failed_generation_emits_failed_frame(client) -> None:
    project_id, generation_id = uuid4(), uuid4()
    tracker = _override_tracker()
    _override_monitor()
    tracker.start(generation_id)
    tracker.fail(generation_id, "LLM exploded")

    with client.websocket_connect(
        f"/api/v1/projects/{project_id}/generations/{generation_id}/stream"
    ) as websocket:
        assert websocket.receive_json() == {"event": "failed", "error": "LLM exploded"}


def test_stream_untracked_generation_replays_persisted_files(client) -> None:
    project_id = uuid4()
    generation = _make_generation(project_id)
    _override_tracker()  # empty: simulates a restarted process
    monitor = _override_monitor()
    monitor.get_generation.return_value = generation

    with client.websocket_connect(
        f"/api/v1/projects/{project_id}/generations/{generation.id}/stream"
    ) as websocket:
        assert websocket.receive_json() == {
            "event": "file",
            "path": "main.py",
            "content": "print('hi')",
        }
        assert websocket.receive_json() == {"event": "complete"}


def test_stream_unknown_generation_emits_failed_frame(client) -> None:
    _override_tracker()
    monitor = _override_monitor()
    monitor.get_generation.side_effect = GenerationNotFoundError("nope")

    with client.websocket_connect(
        f"/api/v1/projects/{uuid4()}/generations/{uuid4()}/stream"
    ) as websocket:
        frame = websocket.receive_json()
        assert frame["event"] == "failed"
        assert "Unknown generation" in frame["error"]


# --- Unchanged read/iterate routes ----------------------------------------------------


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
