"""FastAPI application entry point: middleware, routers, and lifecycle wiring."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from garagedeployer.api.exception_handlers import register_exception_handlers
from garagedeployer.api.routes import (
    builds,
    databases,
    deployments,
    generation,
    git,
    projects,
    system,
    workspace,
)
from garagedeployer.api.security import require_api_key
from garagedeployer.config import get_settings
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.persistence.database import get_engine, init_db
from garagedeployer.logging_config import configure_logging

logger = logging.getLogger(__name__)

_DOCKER_PING_RETRIES = 3
_DOCKER_PING_DELAY_SECONDS = 1.0


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the database schema at startup and probe (non-fatally) for Docker."""
    settings = get_settings()
    # Ensure the default data directory exists before SQLite tries to open a file
    # under it -- sqlite3 does not create parent directories on its own, and every
    # Settings path default (database_url, builds_dir, databases_dir, secrets_file)
    # lives under this directory by convention.
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = get_engine(settings.database_url)
    await init_db(engine)
    # Bounded retry to ride out a Docker daemon that is still starting up (e.g. on a
    # freshly booted host). Still non-fatal: CI/dev/test environments commonly lack a
    # running Docker daemon, and raising here would break TestClient for every API test.
    last_exc: Exception | None = None
    for attempt in range(_DOCKER_PING_RETRIES):
        try:
            await DockerClient().ping()
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if attempt < _DOCKER_PING_RETRIES - 1:
                await asyncio.sleep(_DOCKER_PING_DELAY_SECONDS)
    if last_exc is not None:
        logger.warning(
            "Docker daemon unreachable at startup after %d attempts: %s",
            _DOCKER_PING_RETRIES,
            last_exc,
        )
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    configure_logging()
    settings = get_settings()
    app = FastAPI(title="GarageDeployer API", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = (time.monotonic() - start) * 1000
        logger.info(
            "%s %s -> %s (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Liveness check. Always returns 200 with a static payload."""
        return {"status": "ok"}

    # projects/databases/workspace/git have no WebSocket routes, so whole-router
    # header-based auth is safe. builds/deployments/system/generation apply auth
    # per-route instead (WS routes need the query-param variant; /system/health
    # stays public; generation gained a WS stream in Phase 5a).
    app.include_router(
        projects.router, prefix="/api/v1", dependencies=[Depends(require_api_key)]
    )
    app.include_router(generation.router, prefix="/api/v1")
    app.include_router(builds.router, prefix="/api/v1")
    app.include_router(deployments.router, prefix="/api/v1")
    app.include_router(
        databases.router, prefix="/api/v1", dependencies=[Depends(require_api_key)]
    )
    app.include_router(
        workspace.router, prefix="/api/v1", dependencies=[Depends(require_api_key)]
    )
    app.include_router(git.router, prefix="/api/v1", dependencies=[Depends(require_api_key)])
    app.include_router(system.router, prefix="/api/v1")

    register_exception_handlers(app)
    return app


app = create_app()
