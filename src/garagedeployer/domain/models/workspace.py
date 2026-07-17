"""Workspace domain model: file entries inside a project's working tree."""

from pydantic import BaseModel


class FileEntry(BaseModel):
    """A single file inside a project workspace.

    `path` is always a POSIX-style path relative to the workspace root
    (e.g. "src/app/main.py"), regardless of the host operating system.
    """

    path: str
    size: int
