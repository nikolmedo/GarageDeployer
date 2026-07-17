from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration. Stub — consumed by adapters in later phases."""

    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="GARAGEDEPLOYER_", extra="ignore"
    )

    app_name: str = "GarageDeployer"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    data_dir: Path = Path("data")
    database_url: str = "sqlite+aiosqlite:///./data/garagedeployer.db"
    anthropic_api_key: str | None = None
    secret_key: str | None = None
    docker_network_prefix: str = "gd-net"
    registry_host: str = "localhost"
    registry_port: int = 5000
    builds_dir: Path = Path("data/builds")
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-4-8"
    llm_max_retries: int = 3
    llm_retry_base_delay_seconds: float = 1.0
    llm_max_output_tokens: int = 8192
    openai_compat_base_url: str | None = None
    openai_compat_api_key: str | None = None
    openai_compat_model: str | None = None
    databases_dir: Path = Path("data/databases")
    # Persistent per-project workspaces (editable working trees, git-backed).
    projects_dir: Path = Path("data/projects")
    secrets_file: Path = Path("data/secrets.enc.json")
    db_health_check_timeout_seconds: float = 1.0
    db_health_check_retries: int = 10
    # Dev-friendly default: the production dashboard is served same-origin behind
    # nginx, so CORS only matters for the local Next.js dev server. Widen via the
    # GARAGEDEPLOYER_CORS_ALLOWED_ORIGINS env var when serving from another origin.
    cors_allowed_origins: list[str] = ["http://localhost:3000", "http://localhost"]

    # --- Phase 8: auth (Part A) ---------------------------------------------------
    # Auth is OFF by default: with all three unset, every protected route behaves
    # exactly as it did pre-Phase-8 (a true no-op). Set api_key (Bearer) and/or
    # basic_auth_username+basic_auth_password to enable.
    api_key: str | None = None
    basic_auth_username: str | None = None
    basic_auth_password: str | None = None

    # --- Phase 8: resource limits & timeouts (Part B) -----------------------------
    container_memory_limit: str = "512m"
    container_cpu_limit: float = 1.0
    disk_warning_threshold_percent: float = 90.0
    build_timeout_seconds: float = 600.0
    generation_timeout_seconds: float = 300.0

    # --- Phase 8: backups (Part D) ------------------------------------------------
    backups_dir: Path = Path("data/backups")

    # --- Update checks --------------------------------------------------------------
    # "owner/repo" whose GitHub releases are polled by the update checker.
    github_repo: str = "nikolmedo/GarageDeployer"
    update_check_timeout_seconds: float = 5.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
