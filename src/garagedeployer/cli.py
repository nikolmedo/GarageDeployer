"""GarageDeployer CLI -- a local admin tool.

Talks to the domain/application layer DIRECTLY (constructs Settings/repository/adapters
inline and calls use cases via asyncio.run), NOT through the HTTP API. This is the
operator's tool for a single-node install; the HTTP API is for the dashboard.
"""

import asyncio
import shutil
from pathlib import Path

import typer

from garagedeployer import __version__
from garagedeployer.application.use_cases.create_project import CreateProject
from garagedeployer.application.use_cases.list_projects import ListProjects
from garagedeployer.config import get_settings
from garagedeployer.infrastructure.backup.manager import BackupManager
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.persistence.adapter import SQLAlchemyProjectRepository
from garagedeployer.infrastructure.persistence.database import get_engine, get_sessionmaker
from garagedeployer.logging_config import configure_logging

app = typer.Typer(help="GarageDeployer CLI -- local admin tool.")


def _repository() -> SQLAlchemyProjectRepository:
    settings = get_settings()
    engine = get_engine(settings.database_url)
    sessionmaker = get_sessionmaker(engine)
    return SQLAlchemyProjectRepository(sessionmaker)


def _database_path() -> Path:
    """Parse the on-disk SQLite path from the configured database URL."""
    url = get_settings().database_url
    prefix = "sqlite+aiosqlite:///"
    return Path(url[len(prefix) :]) if url.startswith(prefix) else Path(url)


@app.command()
def serve(host: str = "0.0.0.0", port: int = 8000, reload: bool = False) -> None:
    """Run the GarageDeployer API server."""
    import uvicorn

    configure_logging()
    uvicorn.run("garagedeployer.api.main:app", host=host, port=port, reload=reload)


@app.command(name="list")
def list_projects_cmd() -> None:
    """List all projects."""

    async def _run() -> None:
        projects = await ListProjects(_repository()).execute()
        if not projects:
            typer.echo("No projects found.")
            return
        for p in projects:
            typer.echo(
                f"{p.id}  {p.name:<30}  {p.status.value:<12}  {p.created_at.isoformat()}"
            )

    asyncio.run(_run())


@app.command()
def create(name: str) -> None:
    """Create a new project."""

    async def _run() -> None:
        project = await CreateProject(_repository()).execute(name)
        typer.echo(f"Created project {project.id} ({project.name})")

    asyncio.run(_run())


@app.command()
def logs(project_id: str, service: str | None = typer.Option(None, "--service")) -> None:
    """Show Docker container logs for a deployed project's services."""

    async def _run() -> None:
        client = DockerClient()
        filters = {"label": f"garagedeployer.project_id={project_id}"}
        containers = await client.list_containers(filters=filters, all=True)
        if service:
            containers = [
                c
                for c in containers
                if c.labels.get("garagedeployer.service_name") == service
            ]
        if not containers:
            typer.echo(f"No containers found for project {project_id}.")
            return
        for c in containers:
            typer.echo(f"--- {c.name} ---")
            log_bytes = await asyncio.to_thread(c.logs, tail=200)
            typer.echo(log_bytes.decode(errors="replace"))

    asyncio.run(_run())


@app.command()
def system() -> None:
    """Show Docker images, containers, and disk usage."""

    async def _run() -> None:
        settings = get_settings()
        client = DockerClient()
        images = await client.list_images()
        containers = await client.list_containers(all=True)
        typer.echo(f"Images: {len(images)}")
        for img in images:
            typer.echo(f"  {img.id[:19]}  {', '.join(img.tags) if img.tags else '<none>'}")
        typer.echo(f"Containers: {len(containers)}")
        for c in containers:
            typer.echo(f"  {c.name:<30}  {c.status}")
        disk_target = settings.data_dir if settings.data_dir.exists() else Path(".")
        usage = shutil.disk_usage(disk_target)
        typer.echo(f"Disk: {usage.used / usage.total * 100:.1f}% used")

    asyncio.run(_run())


@app.command(name="update-check")
def update_check() -> None:
    """Check GitHub releases for a newer GarageDeployer version."""

    async def _run() -> None:
        from garagedeployer.infrastructure.updates.checker import UpdateChecker, UpdateCheckError

        settings = get_settings()
        checker = UpdateChecker(
            repo=settings.github_repo,
            current_version=__version__,
            timeout_seconds=settings.update_check_timeout_seconds,
        )
        try:
            result = await checker.check()
        except UpdateCheckError as exc:
            typer.echo(f"Update check failed: {exc}", err=True)
            raise typer.Exit(code=1) from exc

        if result.latest_version is None:
            typer.echo(f"Running {result.current_version}; no releases published yet.")
        elif result.update_available:
            typer.echo(f"Update available: {result.current_version} -> {result.latest_version}")
            if result.release_url:
                typer.echo(f"Release notes: {result.release_url}")
        else:
            typer.echo(f"Up to date ({result.current_version}).")

    asyncio.run(_run())


@app.command()
def backup(output_dir: Path | None = typer.Option(None, "--output-dir")) -> None:
    """Create a backup archive of the database and secrets file."""

    async def _run() -> None:
        settings = get_settings()
        manager = BackupManager(
            _database_path(), settings.secrets_file, output_dir or settings.backups_dir
        )
        path = await manager.create_backup()
        typer.echo(f"Backup created: {path}")

    asyncio.run(_run())


@app.command()
def restore(archive_path: Path) -> None:
    """Restore the database and secrets file from a backup archive.

    Requires the app to be stopped -- restoring under a live server risks corrupting
    an open SQLite file.
    """

    async def _run() -> None:
        import httpx

        settings = get_settings()
        try:
            resp = httpx.get(f"http://{settings.host}:{settings.port}/health", timeout=1.0)
            if resp.status_code == 200:
                typer.echo(
                    "Error: the app appears to be running. Stop it before restoring.",
                    err=True,
                )
                raise typer.Exit(code=1)
        except httpx.RequestError:
            pass  # app not reachable -> safe to proceed

        manager = BackupManager(_database_path(), settings.secrets_file, settings.backups_dir)
        await manager.restore_backup(archive_path)
        typer.echo(f"Restored from {archive_path}")

    asyncio.run(_run())


if __name__ == "__main__":
    app()
