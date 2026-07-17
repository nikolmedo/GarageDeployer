"""Version-control domain models: repository status, file changes, and commits."""

from datetime import datetime

from pydantic import BaseModel, Field


class FileChange(BaseModel):
    """A single changed path in a repository working tree.

    `state` is a coarse, porcelain-agnostic label: one of "added", "modified",
    "deleted", "renamed", "untracked", or "conflicted".
    """

    path: str
    state: str


class RepoStatus(BaseModel):
    """Snapshot of a repository's working-tree state."""

    initialized: bool
    branch: str | None = None
    clean: bool = True
    changes: list[FileChange] = Field(default_factory=list)


class CommitInfo(BaseModel):
    """Metadata describing a single commit."""

    sha: str
    message: str
    author: str
    timestamp: datetime
