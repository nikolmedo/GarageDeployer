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
    terraform_dir: Path = Path("data/terraform")
    cdktf_executable: str = "cdktf"
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-4-8"
    llm_max_retries: int = 3
    llm_retry_base_delay_seconds: float = 1.0
    llm_max_output_tokens: int = 8192
    openai_compat_base_url: str | None = None
    openai_compat_api_key: str | None = None
    openai_compat_model: str | None = None
    generated_projects_dir: Path = Path("data/projects")
    databases_dir: Path = Path("data/databases")
    secrets_file: Path = Path("data/secrets.enc.json")
    db_health_check_timeout_seconds: float = 1.0
    db_health_check_retries: int = 10
    cors_allowed_origins: list[str] = ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
