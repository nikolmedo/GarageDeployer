"""Routes for triggering and iterating on LLM-driven code generation.

Phase 5a: `POST .../generations` no longer blocks until the LLM finishes.
It pre-allocates the generation id, schedules the use case on a background
`asyncio` task, and returns 202 immediately; progress is observable via
`GET .../progress` and the `WS .../stream` endpoint (poll-and-close pattern,
mirroring `builds.stream_build_logs`).

Auth is applied PER ROUTE here (not router-level) because this router now has a
WebSocket route -- see the registration comment in `api/main.py`.

Iteration (`POST .../iterate`) deliberately STAYS synchronous: it refines an
existing generation the caller is actively looking at, and its latency is
acceptable for the feedback loop. Only fresh generations run in the background.
"""

import asyncio
import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status

from garagedeployer.api.dependencies import (
    get_generate_code_use_case,
    get_generation_progress_tracker,
    get_get_project_use_case,
    get_monitor_project_use_case,
)
from garagedeployer.api.schemas import (
    GenerateRequest,
    GenerationProgressResponse,
    GenerationResponse,
    GenerationStartedResponse,
    IterateRequest,
)
from garagedeployer.api.security import require_api_key, require_api_key_ws
from garagedeployer.application.use_cases.generate_code import GenerateCode
from garagedeployer.application.use_cases.get_project import GetProject
from garagedeployer.application.use_cases.monitor_project import MonitorProject
from garagedeployer.domain.exceptions import GenerationNotFoundError, ProjectNotFoundError
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.infrastructure.llm.progress import (
    GenerationProgressTracker,
    ProgressStatus,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["generation"])

_POLL_INTERVAL_SECONDS = 0.5

# Strong references to in-flight generation tasks: asyncio only keeps weak
# references to tasks, so without this set a running generation could be
# garbage-collected mid-flight.
_background_tasks: set[asyncio.Task[None]] = set()


async def _run_generation(
    use_case: GenerateCode,
    tracker: GenerationProgressTracker,
    project_id: UUID,
    generation_id: UUID,
    body: GenerateRequest,
) -> None:
    """Background body of a generation: run the use case, feeding the tracker.

    Phase 5b: files stream into the tracker WHILE the LLM runs, via the
    `on_file` preview callback threaded down to the code generator. After the
    use case returns, any file the stream did not deliver (buffered-fallback
    providers, secret-withheld previews later cleared, content drift) is topped
    up from the authoritative `result_code`, so the WS always ends up carrying
    the exact persisted file set.

    The use case already persists the FAILED project status on any exception;
    this wrapper's only job is to mirror the outcome into the in-memory tracker
    so the progress/WS endpoints see it. It must never let an exception escape
    (the task would die silently), hence the broad catch + log.
    """
    streamed: dict[str, str] = {}

    def _on_file(path: str, content: str) -> None:
        streamed[path] = content
        tracker.emit_file(generation_id, path, content)

    try:
        generation = await use_case.execute(
            project_id,
            body.prompt,
            context={"app_type": body.app_type, "services": body.services},
            generation_id=generation_id,
            on_file=_on_file,
        )
    except Exception as exc:  # noqa: BLE001 - background task must never die silently
        logger.exception("Background generation %s failed", generation_id)
        tracker.fail(generation_id, str(exc))
        return
    for path, content in generation.result_code.items():
        if streamed.get(path) != content:
            tracker.emit_file(generation_id, path, content)
    tracker.complete(generation_id)


@router.post(
    "/projects/{project_id}/generations",
    response_model=GenerationStartedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_generation(
    project_id: UUID,
    body: GenerateRequest,
    use_case: GenerateCode = Depends(get_generate_code_use_case),
    get_project: GetProject = Depends(get_get_project_use_case),
    tracker: GenerationProgressTracker = Depends(get_generation_progress_tracker),
    _: None = Depends(require_api_key),
) -> GenerationStartedResponse:
    """Start generating code for a project in the background (202 Accepted)."""
    await get_project.execute(project_id)  # surfaces 404 before scheduling anything
    generation_id = uuid4()
    tracker.start(generation_id)
    task = asyncio.create_task(
        _run_generation(use_case, tracker, project_id, generation_id, body)
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return GenerationStartedResponse(id=generation_id, status="running")


@router.get(
    "/projects/{project_id}/generations/{generation_id}/progress",
    response_model=GenerationProgressResponse,
)
async def get_generation_progress(
    project_id: UUID,
    generation_id: UUID,
    tracker: GenerationProgressTracker = Depends(get_generation_progress_tracker),
    monitor: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> GenerationProgressResponse:
    """Return a background generation's progress.

    Falls back to the persisted Generation when the in-memory tracker has no
    entry (finished long ago, or the process restarted); 404 if neither knows it.
    """
    progress = tracker.get(generation_id)
    if progress is not None:
        return GenerationProgressResponse(
            status=progress.status.value,
            files_so_far=[path for path, _ in progress.files],
            error=progress.error,
        )
    generation = await monitor.get_generation(project_id, generation_id)  # may 404
    return GenerationProgressResponse(
        status=_persisted_status(generation),
        files_so_far=list(generation.result_code.keys()),
        error=None,
    )


def _persisted_status(generation: Generation) -> str:
    if generation.status == GenerationStatus.COMPLETED:
        return ProgressStatus.COMPLETE.value
    if generation.status == GenerationStatus.FAILED:
        return ProgressStatus.FAILED.value
    return ProgressStatus.RUNNING.value


@router.websocket("/projects/{project_id}/generations/{generation_id}/stream")
async def stream_generation(
    websocket: WebSocket,
    project_id: UUID,
    generation_id: UUID,
    tracker: GenerationProgressTracker = Depends(get_generation_progress_tracker),
    monitor: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key_ws),
) -> None:
    """Stream generation progress: file frames, then a terminal frame.

    Poll-and-close over the in-memory tracker (same pattern as the build-log
    WS): emits `{"event": "file", "path", "content"}` for every produced file,
    then exactly one of `{"event": "complete"}` or `{"event": "failed",
    "error"}` and closes. Falls back to the persisted Generation when the
    tracker has no entry.
    """
    await websocket.accept()
    sent = 0
    try:
        while True:
            progress = tracker.get(generation_id)
            if progress is None:
                await _stream_persisted(websocket, monitor, project_id, generation_id)
                break
            for path, content in progress.files[sent:]:
                await websocket.send_json({"event": "file", "path": path, "content": content})
            sent = len(progress.files)
            if progress.status == ProgressStatus.COMPLETE:
                await websocket.send_json({"event": "complete"})
                break
            if progress.status == ProgressStatus.FAILED:
                await websocket.send_json({"event": "failed", "error": progress.error})
                break
            await asyncio.sleep(_POLL_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass  # already closed


async def _stream_persisted(
    websocket: WebSocket,
    monitor: MonitorProject,
    project_id: UUID,
    generation_id: UUID,
) -> None:
    """Replay a generation the tracker no longer knows from the database."""
    try:
        generation = await monitor.get_generation(project_id, generation_id)
    except (ProjectNotFoundError, GenerationNotFoundError):
        await websocket.send_json(
            {"event": "failed", "error": f"Unknown generation {generation_id}"}
        )
        return
    if generation.status == GenerationStatus.COMPLETED:
        for path, content in generation.result_code.items():
            await websocket.send_json({"event": "file", "path": path, "content": content})
        await websocket.send_json({"event": "complete"})
    else:
        # FAILED, or in-flight state lost to a restart -- either way it will
        # never complete through this socket.
        await websocket.send_json(
            {"event": "failed", "error": f"Generation {generation_id} did not complete"}
        )


@router.get("/projects/{project_id}/generations", response_model=list[GenerationResponse])
async def list_generations(
    project_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> list[GenerationResponse]:
    """List every generation belonging to a project."""
    generations = await use_case.list_generations(project_id)
    return [GenerationResponse.from_domain(g) for g in generations]


@router.get(
    "/projects/{project_id}/generations/{generation_id}",
    response_model=GenerationResponse,
)
async def get_generation(
    project_id: UUID,
    generation_id: UUID,
    use_case: MonitorProject = Depends(get_monitor_project_use_case),
    _: None = Depends(require_api_key),
) -> GenerationResponse:
    """Retrieve a specific generation belonging to a project."""
    generation = await use_case.get_generation(project_id, generation_id)
    return GenerationResponse.from_domain(generation)


@router.post(
    "/projects/{project_id}/generations/{generation_id}/iterate",
    response_model=GenerationResponse,
)
async def iterate_generation(
    project_id: UUID,
    generation_id: UUID,
    body: IterateRequest,
    use_case: GenerateCode = Depends(get_generate_code_use_case),
    _: None = Depends(require_api_key),
) -> GenerationResponse:
    """Refine an existing generation based on user feedback (synchronous)."""
    generation = await use_case.iterate(project_id, generation_id, body.feedback)
    return GenerationResponse.from_domain(generation)
