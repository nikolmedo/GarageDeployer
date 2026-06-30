"""Service domain model.

Phase 0 stub to be expanded with business logic in Phase 1.
"""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ServiceType(str, Enum):
    """Kind of service that can be deployed alongside a project."""

    WEB_APP = "web_app"
    API_BACKEND = "api_backend"
    DATABASE = "database"
    CACHE = "cache"
    WORKER = "worker"


class Service(BaseModel):
    """A deployable service unit (web app, API, database, cache, or worker)."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    status: ServiceType = ServiceType.WEB_APP
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
