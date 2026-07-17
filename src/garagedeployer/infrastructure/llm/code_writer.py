"""Writes a Generation's result_code to disk.

Infrastructure — real disk I/O. Guards against path traversal in LLM-generated
relative paths before ever touching the filesystem.
"""

from pathlib import Path

from garagedeployer.domain.models.generation import Generation
from garagedeployer.infrastructure.workspace.paths import safe_join

# Canonical implementation now lives in infrastructure/workspace/paths.py; kept
# under its historical private name so existing imports/tests stay valid.
_safe_join = safe_join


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
