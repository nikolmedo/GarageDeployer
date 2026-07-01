from pathlib import Path
from uuid import uuid4

import pytest

from garagedeployer.domain.exceptions import PathTraversalError
from garagedeployer.domain.models.generation import Generation
from garagedeployer.infrastructure.llm.code_writer import write_generation


def _generation(result_code: dict[str, str]) -> Generation:
    return Generation(
        project_id=uuid4(),
        name="gen-1",
        prompt="build me a todo list app",
        result_code=result_code,
    )


def test_write_generation_creates_files_under_project_dir(tmp_path: Path) -> None:
    generation = _generation(
        {"Dockerfile": "FROM python:3.12-slim\n", "main.py": "print('hi')\n"}
    )

    project_dir = write_generation(generation, tmp_path)

    assert project_dir == tmp_path / str(generation.project_id)
    assert (project_dir / "Dockerfile").read_text(encoding="utf-8") == "FROM python:3.12-slim\n"
    assert (project_dir / "main.py").read_text(encoding="utf-8") == "print('hi')\n"


def test_write_generation_rejects_parent_directory_traversal(tmp_path: Path) -> None:
    generation = _generation({"../outside.txt": "malicious content\n"})

    with pytest.raises(PathTraversalError):
        write_generation(generation, tmp_path)


def test_write_generation_rejects_absolute_path(tmp_path: Path) -> None:
    generation_unix = _generation({"/etc/passwd": "malicious content\n"})
    with pytest.raises(PathTraversalError):
        write_generation(generation_unix, tmp_path)

    generation_windows = _generation({"C:\\Windows\\x.txt": "malicious content\n"})
    with pytest.raises(PathTraversalError):
        write_generation(generation_windows, tmp_path)


def test_write_generation_creates_nested_directories(tmp_path: Path) -> None:
    generation = _generation({"src/app/main.py": "print('nested')\n"})

    project_dir = write_generation(generation, tmp_path)

    assert (project_dir / "src" / "app" / "main.py").read_text(encoding="utf-8") == (
        "print('nested')\n"
    )
