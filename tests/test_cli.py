"""Tests for the GarageDeployer CLI (Phase 8, Part E).

Isolation: the CLI reads config via the lru_cached `get_settings()` directly (not
DI), so each test sets GARAGEDEPLOYER_* env vars and clears the cache. The SQLite
schema is created up front with `init_db` (the CLI itself never runs migrations;
in production the server's lifespan does that).
"""

import asyncio
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from garagedeployer.cli import app
from garagedeployer.config import get_settings
from garagedeployer.infrastructure.docker.client import DockerClient
from garagedeployer.infrastructure.persistence.database import get_engine, init_db

runner = CliRunner()


@pytest.fixture
def cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_url = f"sqlite+aiosqlite:///{tmp_path}/cli.db"
    monkeypatch.setenv("GARAGEDEPLOYER_DATABASE_URL", db_url)
    monkeypatch.setenv("GARAGEDEPLOYER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GARAGEDEPLOYER_BACKUPS_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("GARAGEDEPLOYER_SECRETS_FILE", str(tmp_path / "secrets.enc.json"))
    # Point restore's liveness probe at a port nothing is listening on, so it fails
    # fast with a RequestError (== "app not running -> safe to proceed").
    monkeypatch.setenv("GARAGEDEPLOYER_HOST", "127.0.0.1")
    monkeypatch.setenv("GARAGEDEPLOYER_PORT", "8899")
    get_settings.cache_clear()

    async def _init() -> None:
        engine = get_engine(db_url)
        await init_db(engine)
        await engine.dispose()

    asyncio.run(_init())
    yield tmp_path
    get_settings.cache_clear()


def _mock_docker(monkeypatch: pytest.MonkeyPatch, *, images=None, containers=None) -> MagicMock:
    client = MagicMock(spec=DockerClient)
    client.list_images.return_value = images or []
    client.list_containers.return_value = containers or []
    monkeypatch.setattr("garagedeployer.cli.DockerClient", lambda: client)
    return client


def test_list_empty(cli_env: Path) -> None:
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert "No projects found." in result.output


def test_create_then_list(cli_env: Path) -> None:
    create = runner.invoke(app, ["create", "myproject"])
    assert create.exit_code == 0
    assert "Created project" in create.output

    listing = runner.invoke(app, ["list"])
    assert listing.exit_code == 0
    assert "myproject" in listing.output


def test_backup_creates_archive(cli_env: Path) -> None:
    result = runner.invoke(app, ["backup"])
    assert result.exit_code == 0
    assert "Backup created:" in result.output
    archives = list((cli_env / "backups").glob("garagedeployer-backup-*.tar.gz"))
    assert len(archives) == 1


def test_restore_from_backup(cli_env: Path) -> None:
    # Create a project + backup, then restore into a corrupted DB and confirm success.
    runner.invoke(app, ["create", "before-backup"])
    backup = runner.invoke(app, ["backup"])
    archive_line = next(
        line for line in backup.output.splitlines() if "Backup created:" in line
    )
    archive_path = archive_line.split("Backup created:", 1)[1].strip()

    (cli_env / "cli.db").write_bytes(b"corrupted")

    result = runner.invoke(app, ["restore", archive_path])
    assert result.exit_code == 0, result.output
    assert "Restored from" in result.output


def test_serve_invokes_uvicorn(cli_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn

    called = {}

    def _fake_run(app_path: str, **kwargs: object) -> None:
        called["app"] = app_path
        called["kwargs"] = kwargs

    monkeypatch.setattr(uvicorn, "run", _fake_run)
    result = runner.invoke(app, ["serve", "--port", "9001"])
    assert result.exit_code == 0
    assert called["app"] == "garagedeployer.api.main:app"
    assert called["kwargs"]["port"] == 9001


def test_system_reports_counts_and_disk(cli_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_docker(monkeypatch)
    result = runner.invoke(app, ["system"])
    assert result.exit_code == 0, result.output
    assert "Images: 0" in result.output
    assert "Containers: 0" in result.output
    assert "Disk:" in result.output


def test_logs_no_containers(cli_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _mock_docker(monkeypatch)
    result = runner.invoke(app, ["logs", "some-project-id"])
    assert result.exit_code == 0
    assert "No containers found" in result.output
