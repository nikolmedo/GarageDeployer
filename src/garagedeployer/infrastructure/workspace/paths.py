"""Path-traversal guard shared by every adapter that writes user/LLM paths to disk.

Canonical home of `safe_join` (hoisted from `infrastructure/llm/code_writer.py`,
which re-imports it): given a base directory and an untrusted relative path,
return the resolved target path or raise `PathTraversalError`.
"""

import re
from pathlib import Path, PurePosixPath

from garagedeployer.domain.exceptions import PathTraversalError


def safe_join(base: Path, rel_path: str) -> Path:
    """Join `rel_path` onto `base`, rejecting any path that escapes `base`."""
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
