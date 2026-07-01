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


@lru_cache
def get_settings() -> Settings:
    return Settings()
