"""Writes a Generation's result_code to disk.

Infrastructure — real disk I/O. Guards against path traversal in LLM-generated
relative paths before ever touching the filesystem.
"""

import re
from pathlib import Path, PurePosixPath

from garagedeployer.domain.exceptions import PathTraversalError
from garagedeployer.domain.models.generation import Generation


def _safe_join(base: Path, rel_path: str) -> Path:
    if not rel_path or rel_path.strip() != rel_path:
        raise PathTraversalError(f"Invalid path: {rel_path!r}")
    candidate = PurePosixPath(rel_path)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise PathTraversalError(f"Unsafe path in generated code: {rel_path!r}")
    if re.match(r"^[a-zA-Z]:[\\/]", rel_path) or rel_path.startswith("\\\\") or rel_path.startswith(
        "/"
    ):
        raise PathTraversalError(f"Unsafe path in generated code: {rel_path!r}")
    resolved_base = base.resolve()
    target = (resolved_base / Path(rel_path)).resolve()
    if not target.is_relative_to(resolved_base):
        raise PathTraversalError(f"Path escapes project directory: {rel_path!r}")
    return target


def write_generation(generation: Generation, base_dir: Path) -> Path:
    """Write generation.result_code to base_dir/{project_id}/.

    Returns the project directory path.
    """
    project_dir = base_dir / str(generation.project_id)
    project_dir.mkdir(parents=True, exist_ok=True)
    for rel_path, content in generation.result_code.items():
        target = _safe_join(project_dir, rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return project_dir
