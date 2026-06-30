"""Generation domain model."""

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
    project_id: UUID
    name: str
    status: GenerationStatus = GenerationStatus.PENDING
    prompt: str
    result_code: dict[str, str] = Field(default_factory=dict)
    feedback_history: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def record_feedback(self, feedback: str) -> None:
        """Append user feedback to the generation's feedback history."""
        self.feedback_history.append(feedback)
