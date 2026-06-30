"""Service domain model."""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator


class ServiceType(str, Enum):
    """Kind of service that can be deployed alongside a project."""

    WEB_APP = "web_app"
    API_BACKEND = "api_backend"
    DATABASE = "database"
    CACHE = "cache"
    WORKER = "worker"


class DatabaseType(str, Enum):
    """Concrete database engine backing a DATABASE-typed service."""

    POSTGRESQL = "postgresql"
    MYSQL = "mysql"
    REDIS = "redis"
    MONGODB = "mongodb"
    SQLITE = "sqlite"


class Service(BaseModel):
    """A deployable service unit (web app, API, database, cache, or worker)."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    type: ServiceType = ServiceType.WEB_APP
    db_type: DatabaseType | None = None
    port_mapping: dict[int, int] = Field(default_factory=dict)
    env_vars: dict[str, str] = Field(default_factory=dict)
    volumes: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def _validate_db_type_matches_service_type(self) -> "Service":
        if self.type == ServiceType.DATABASE and self.db_type is None:
            raise ValueError("db_type is required when type is DATABASE")
        if self.type != ServiceType.DATABASE and self.db_type is not None:
            raise ValueError("db_type must not be set when type is not DATABASE")
        return self
