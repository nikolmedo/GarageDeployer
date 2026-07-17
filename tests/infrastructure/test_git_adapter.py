"""Integration tests for SubprocessGit against real temporary repositories.

Skipped entirely when git is not installed (`GitNotAvailableError` is exactly
what production raises in that case, mapped to HTTP 503). Clone tests use a
local directory as the remote -- allowed at the adapter level; the https-only
guard lives in the ImportProject use case, not here.
"""

import shutil
from pathlib import Path

import pytest

from garagedeployer.domain.exceptions import NothingToCommitError
from garagedeployer.infrastructure.git.adapter import SubprocessGit

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None, reason="git executable not installed"
)


@pytest.fixture
def git() -> SubprocessGit:
    return SubprocessGit()


@pytest.fixture
def repo_dir(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    return repo


async def test_is_repo_false_then_true_after_init(git: SubprocessGit, repo_dir: Path) -> None:
    assert not await git.is_repo(repo_dir)

    await git.init(repo_dir)

    assert await git.is_repo(repo_dir)


async def test_status_uninitialized_directory(git: SubprocessGit, repo_dir: Path) -> None:
    status = await git.status(repo_dir)

    assert status.initialized is False
    assert status.clean is True
    assert status.changes == []


async def test_status_reports_untracked_then_clean_after_commit(
    git: SubprocessGit, repo_dir: Path
) -> None:
    await git.init(repo_dir)
    (repo_dir / "main.py").write_text("print('hi')\n", encoding="utf-8")

    dirty = await git.status(repo_dir)
    assert dirty.initialized is True
    assert dirty.clean is False
    assert len(dirty.changes) == 1
    assert dirty.changes[0].path == "main.py"
    assert dirty.changes[0].state == "untracked"

    await git.commit(repo_dir, "initial commit")

    clean = await git.status(repo_dir)
    assert clean.clean is True
    assert clean.changes == []
    assert clean.branch is not None


async def test_commit_returns_commit_info_and_log_lists_it(
    git: SubprocessGit, repo_dir: Path
) -> None:
    await git.init(repo_dir)
    (repo_dir / "a.txt").write_text("one\n", encoding="utf-8")
    first = await git.commit(repo_dir, "first")
    (repo_dir / "a.txt").write_text("two\n", encoding="utf-8")
    second = await git.commit(repo_dir, "second")

    assert len(first.sha) == 40
    assert first.message == "first"
    assert first.author == "GarageDeployer"
    assert first.timestamp.tzinfo is not None

    log = await git.log(repo_dir, limit=10)
    assert [c.message for c in log] == ["second", "first"]
    assert log[0].sha == second.sha


async def test_log_on_empty_or_uninitialized_repo_returns_empty(
    git: SubprocessGit, repo_dir: Path
) -> None:
    assert await git.log(repo_dir) == []
    await git.init(repo_dir)
    assert await git.log(repo_dir) == []  # initialized but no commits yet


async def test_commit_with_nothing_to_commit_raises(git: SubprocessGit, repo_dir: Path) -> None:
    await git.init(repo_dir)
    (repo_dir / "a.txt").write_text("one\n", encoding="utf-8")
    await git.commit(repo_dir, "first")

    with pytest.raises(NothingToCommitError):
        await git.commit(repo_dir, "empty")


async def test_diff_shows_uncommitted_modification(git: SubprocessGit, repo_dir: Path) -> None:
    await git.init(repo_dir)
    (repo_dir / "a.txt").write_text("one\n", encoding="utf-8")
    await git.commit(repo_dir, "first")
    (repo_dir / "a.txt").write_text("two\n", encoding="utf-8")

    diff = await git.diff(repo_dir)

    assert "-one" in diff
    assert "+two" in diff

    scoped = await git.diff(repo_dir, "a.txt")
    assert "+two" in scoped
    assert await git.diff(repo_dir, "missing.txt") == ""


async def test_diff_on_uninitialized_directory_is_empty(
    git: SubprocessGit, repo_dir: Path
) -> None:
    assert await git.diff(repo_dir) == ""


async def test_commit_specific_paths_only(git: SubprocessGit, repo_dir: Path) -> None:
    await git.init(repo_dir)
    (repo_dir / "included.txt").write_text("in\n", encoding="utf-8")
    (repo_dir / "excluded.txt").write_text("out\n", encoding="utf-8")

    await git.commit(repo_dir, "partial", paths=["included.txt"])

    status = await git.status(repo_dir)
    assert [c.path for c in status.changes] == ["excluded.txt"]


async def test_clone_from_local_directory(
    git: SubprocessGit, repo_dir: Path, tmp_path: Path
) -> None:
    await git.init(repo_dir)
    (repo_dir / "cloned.txt").write_text("hello\n", encoding="utf-8")
    await git.commit(repo_dir, "seed")

    dest = tmp_path / "clone"
    await git.clone(str(repo_dir), dest, depth=1)

    assert (dest / "cloned.txt").read_text(encoding="utf-8") == "hello\n"
    assert await git.is_repo(dest)
    log = await git.log(dest)
    assert [c.message for c in log] == ["seed"]
