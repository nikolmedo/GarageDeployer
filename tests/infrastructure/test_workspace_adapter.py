"""Unit tests for LocalWorkspace (persistent project working trees on disk)."""

from pathlib import Path
from uuid import uuid4

import pytest

from garagedeployer.domain.exceptions import (
    BinaryFileError,
    FileNotInWorkspaceError,
    FileTooLargeError,
    PathTraversalError,
    WorkspaceNotFoundError,
)
from garagedeployer.infrastructure.workspace.adapter import (
    _MAX_FILE_SIZE_BYTES,
    LocalWorkspace,
)


@pytest.fixture
def workspace(tmp_path: Path) -> LocalWorkspace:
    return LocalWorkspace(tmp_path)


async def test_materialize_then_list_read_roundtrip(workspace: LocalWorkspace) -> None:
    project_id = uuid4()
    await workspace.materialize(
        project_id, {"main.py": "print('hi')\n", "src/app/util.py": "x = 1\n"}
    )

    entries = await workspace.list_files(project_id)

    assert [e.path for e in entries] == ["main.py", "src/app/util.py"]
    assert all(e.size > 0 for e in entries)
    assert await workspace.read_file(project_id, "src/app/util.py") == "x = 1\n"


async def test_exists_and_root(workspace: LocalWorkspace, tmp_path: Path) -> None:
    project_id = uuid4()
    assert workspace.root(project_id) == tmp_path / str(project_id)
    assert not await workspace.exists(project_id)

    await workspace.materialize(project_id, {"a.txt": "a"})

    assert await workspace.exists(project_id)


async def test_list_files_skips_git_directory(workspace: LocalWorkspace, tmp_path: Path) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})
    git_dir = tmp_path / str(project_id) / ".git" / "objects"
    git_dir.mkdir(parents=True)
    (git_dir / "abc123").write_text("blob")

    entries = await workspace.list_files(project_id)

    assert [e.path for e in entries] == ["main.py"]


async def test_paths_under_git_are_invisible(workspace: LocalWorkspace, tmp_path: Path) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})
    (tmp_path / str(project_id) / ".git").mkdir()
    (tmp_path / str(project_id) / ".git" / "config").write_text("[core]")

    with pytest.raises(FileNotInWorkspaceError):
        await workspace.read_file(project_id, ".git/config")
    with pytest.raises(FileNotInWorkspaceError):
        await workspace.write_file(project_id, ".git/hooks/evil", "#!/bin/sh")
    with pytest.raises(FileNotInWorkspaceError):
        await workspace.delete_file(project_id, ".git/config")


@pytest.mark.parametrize("bad_path", ["../outside.txt", "/etc/passwd", "a/../../b"])
async def test_read_file_rejects_traversal(workspace: LocalWorkspace, bad_path: str) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})

    with pytest.raises(PathTraversalError):
        await workspace.read_file(project_id, bad_path)


async def test_write_file_rejects_traversal(workspace: LocalWorkspace) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})

    with pytest.raises(PathTraversalError):
        await workspace.write_file(project_id, "../escape.txt", "nope")


async def test_read_binary_file_raises(workspace: LocalWorkspace, tmp_path: Path) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})
    (tmp_path / str(project_id) / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\xfe")

    with pytest.raises(BinaryFileError):
        await workspace.read_file(project_id, "logo.png")


async def test_read_oversized_file_raises(workspace: LocalWorkspace, tmp_path: Path) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})
    big = tmp_path / str(project_id) / "big.txt"
    big.write_bytes(b"a" * (_MAX_FILE_SIZE_BYTES + 1))

    with pytest.raises(FileTooLargeError):
        await workspace.read_file(project_id, "big.txt")


async def test_read_missing_file_raises(workspace: LocalWorkspace) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})

    with pytest.raises(FileNotInWorkspaceError):
        await workspace.read_file(project_id, "nope.py")


async def test_read_from_missing_workspace_raises(workspace: LocalWorkspace) -> None:
    with pytest.raises(WorkspaceNotFoundError):
        await workspace.read_file(uuid4(), "main.py")


async def test_list_missing_workspace_raises(workspace: LocalWorkspace) -> None:
    with pytest.raises(WorkspaceNotFoundError):
        await workspace.list_files(uuid4())


async def test_write_creates_parent_directories(workspace: LocalWorkspace) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"main.py": "pass\n"})

    await workspace.write_file(project_id, "deep/nested/new.py", "y = 2\n")

    assert await workspace.read_file(project_id, "deep/nested/new.py") == "y = 2\n"


async def test_delete_file(workspace: LocalWorkspace) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"a.py": "1", "b.py": "2"})

    await workspace.delete_file(project_id, "a.py")

    assert [e.path for e in await workspace.list_files(project_id)] == ["b.py"]
    with pytest.raises(FileNotInWorkspaceError):
        await workspace.delete_file(project_id, "a.py")


async def test_remove_deletes_workspace_including_readonly(
    workspace: LocalWorkspace, tmp_path: Path
) -> None:
    import stat

    project_id = uuid4()
    await workspace.materialize(project_id, {"a.py": "1"})
    locked = tmp_path / str(project_id) / "locked.pack"
    locked.write_text("data")
    locked.chmod(stat.S_IREAD)  # read-only, like git pack files on Windows

    await workspace.remove(project_id)

    assert not await workspace.exists(project_id)
    # Removing again is a harmless no-op.
    await workspace.remove(project_id)


async def test_materialize_preserves_unrelated_files(workspace: LocalWorkspace) -> None:
    project_id = uuid4()
    await workspace.materialize(project_id, {"keep.py": "old"})

    await workspace.materialize(project_id, {"new.py": "new"})

    paths = [e.path for e in await workspace.list_files(project_id)]
    assert paths == ["keep.py", "new.py"]
