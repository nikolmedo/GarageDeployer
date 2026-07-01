"""FastAPI application entry point: middleware, routers, and lifecycle wiring."""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from garagedeployer.api.exception_handlers import register_exception_handlers
from garagedeployer.api.routes import builds, databases, deployments, generation, projects, system
from garagedeployer.config import get_settings
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.persistence.database import get_engine, init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the database schema at startup and probe (non-fatally) for Docker."""
    settings = get_settings()
    # Ensure the default data directory exists before SQLite tries to open a file
    # under it -- sqlite3 does not create parent directories on its own, and every
    # Settings path default (database_url, builds_dir, databases_dir, secrets_file,
    # generated_projects_dir) lives under this directory by convention.
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = get_engine(settings.database_url)
    await init_db(engine)
    try:
        await DockerClient().ping()
    except Exception as exc:
        # Non-fatal: CI/dev/test environments commonly lack a running Docker daemon.
        # Raising here would break TestClient instantiation for every API test.
        logger.warning("Docker daemon unreachable at startup: %s", exc)
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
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

    app.include_router(projects.router, prefix="/api/v1")
    app.include_router(generation.router, prefix="/api/v1")
    app.include_router(builds.router, prefix="/api/v1")
    app.include_router(deployments.router, prefix="/api/v1")
    app.include_router(databases.router, prefix="/api/v1")
    app.include_router(system.router, prefix="/api/v1")

    register_exception_handlers(app)
    return app


app = create_app()
