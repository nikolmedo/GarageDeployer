"""Generation domain model.

Phase 0 stub to be expanded with business logic in Phase 1.
"""

from datetime import UTC, datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class GenerationStatus(str, Enum):
    """Lifecycle status of an LLM code generation."""

    PENDING = "pending"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class Generation(BaseModel):
    """A unit of LLM-generated code, produced from a prompt."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    status: GenerationStatus = GenerationStatus.PENDING
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
