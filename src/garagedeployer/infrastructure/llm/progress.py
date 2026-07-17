"""In-memory progress tracking for background code generations.

Mirrors the build adapter's in-memory log-cache precedent: a process-wide
singleton (wired via `@lru_cache` in `api/dependencies.py`) records, per
generation id, the run status and the files emitted so far. With Phase 5b,
files arrive one-by-one WHILE the LLM streams (via the `on_file` preview
callback); providers without native streaming still deliver a single burst at
the end through the same interface, so the WS contract is identical either way.

State is lost on process restart -- an accepted home-server MVP trade-off (the
project itself still ends FAILED via the existing timeout path, and readers
fall back to the persisted Generation).
"""

from dataclasses import dataclass, field
from enum import Enum
from uuid import UUID


class ProgressStatus(str, Enum):
    """Run state of a tracked generation."""

    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"


@dataclass
class GenerationProgress:
    """Mutable per-generation progress record."""

    status: ProgressStatus = ProgressStatus.RUNNING
    files: list[tuple[str, str]] = field(default_factory=list)  # (path, content)
    error: str | None = None


class GenerationProgressTracker:
    """Tracks in-flight generations for the progress endpoint and WS stream.

    Single-event-loop access only (route handlers and `asyncio` tasks), so no
    locking is needed -- the same assumption the build log cache makes.
    """

    def __init__(self) -> None:
        self._entries: dict[UUID, GenerationProgress] = {}

    def start(self, generation_id: UUID) -> None:
        """Register a generation as running (resets any previous record)."""
        self._entries[generation_id] = GenerationProgress()

    def emit_file(self, generation_id: UUID, path: str, content: str) -> None:
        """Record one produced file for a running generation."""
        entry = self._entries.get(generation_id)
        if entry is not None:
            entry.files.append((path, content))

    def complete(self, generation_id: UUID) -> None:
        """Mark a generation as successfully completed."""
        entry = self._entries.get(generation_id)
        if entry is not None:
            entry.status = ProgressStatus.COMPLETE

    def fail(self, generation_id: UUID, error: str) -> None:
        """Mark a generation as failed with a human-readable error."""
        entry = self._entries.get(generation_id)
        if entry is not None:
            entry.status = ProgressStatus.FAILED
            entry.error = error

    def get(self, generation_id: UUID) -> GenerationProgress | None:
        """Return the progress record for a generation, or None if untracked."""
        return self._entries.get(generation_id)
