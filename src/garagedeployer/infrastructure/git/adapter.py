"""Subprocess-git implementation of the VersionControl port.

Design notes:

- **Git CLI as the porcelain.** Pure-Python alternatives (dulwich) lack robust
  status/diff/clone porcelain; the git CLI is universal. The port keeps it
  swappable.
- **`subprocess.run` inside `asyncio.to_thread`,** NOT `asyncio.create_subprocess_exec`:
  the latter requires the Proactor event loop on Windows, which selector-based
  test loops don't provide. One blocking call per short-lived git command in a
  worker thread is simpler and loop-policy-agnostic. This is the ONE subprocess
  approach used consistently in this adapter.
- **Forced identity and line endings.** Every invocation passes
  `-c core.autocrlf=false -c user.name=GarageDeployer
  -c user.email=garagedeployer@localhost` so commits work on hosts with no
  global git config and checkouts are byte-stable across OSes.
- **Capability check.** `shutil.which("git")` runs before every command; a
  missing binary raises `GitNotAvailableError` (mapped to HTTP 503).
- **No push in the MVP** -- see the port docstring.
"""

import shutil
import subprocess
from asyncio import to_thread
from datetime import datetime
from pathlib import Path

from garagedeployer.domain.exceptions import (
    GitCommandError,
    GitNotAvailableError,
    NothingToCommitError,
)
from garagedeployer.domain.models.vcs import CommitInfo, FileChange, RepoStatus
from garagedeployer.domain.ports.version_control import VersionControl

_GIT_TIMEOUT_SECONDS = 120.0
_LOG_FORMAT = "%H%x00%s%x00%an%x00%aI"

_BASE_CONFIG = (
    "-c",
    "core.autocrlf=false",
    "-c",
    "user.name=GarageDeployer",
    "-c",
    "user.email=garagedeployer@localhost",
)


def _porcelain_state(xy: str) -> str:
    """Map a `status --porcelain=v1` XY code to a coarse change state."""
    if xy == "??":
        return "untracked"
    if "U" in xy or xy in ("AA", "DD"):
        return "conflicted"
    code = xy[0] if xy[0] != " " else xy[1]
    return {
        "A": "added",
        "M": "modified",
        "D": "deleted",
        "R": "renamed",
        "C": "added",
        "T": "modified",
    }.get(code, "modified")


class SubprocessGit(VersionControl):
    """Runs the `git` CLI against project workspace directories."""

    async def is_repo(self, path: Path) -> bool:
        return (path / ".git").is_dir()

    async def init(self, path: Path) -> None:
        await self._run(["init"], cwd=path)

    async def status(self, path: Path) -> RepoStatus:
        if not await self.is_repo(path):
            return RepoStatus(initialized=False, branch=None, clean=True, changes=[])
        out = await self._run(["status", "--porcelain=v1", "--untracked-files=all"], cwd=path)
        changes: list[FileChange] = []
        for line in out.splitlines():
            if len(line) < 4:
                continue
            xy, rest = line[:2], line[3:]
            # Renames are reported as "old -> new"; surface the new path.
            file_path = rest.split(" -> ", 1)[-1].strip().strip('"')
            changes.append(FileChange(path=file_path, state=_porcelain_state(xy)))
        branch_out = await self._run(["branch", "--show-current"], cwd=path)
        branch = branch_out.strip() or None
        return RepoStatus(
            initialized=True, branch=branch, clean=not changes, changes=changes
        )

    async def diff(self, path: Path, file_path: str | None = None) -> str:
        if not await self.is_repo(path):
            return ""
        args = ["diff", "HEAD"] if await self._has_head(path) else ["diff"]
        if file_path is not None:
            args += ["--", file_path]
        return await self._run(args, cwd=path)

    async def commit(
        self, path: Path, message: str, paths: list[str] | None = None
    ) -> CommitInfo:
        if paths:
            await self._run(["add", "--", *paths], cwd=path)
        else:
            await self._run(["add", "-A"], cwd=path)
        try:
            await self._run(["commit", "-m", message], cwd=path)
        except GitCommandError as exc:
            if "nothing to commit" in str(exc) or "nothing added to commit" in str(exc):
                raise NothingToCommitError(f"Nothing to commit in {path}") from exc
            raise
        commits = await self.log(path, limit=1)
        if not commits:  # pragma: no cover - commit just succeeded
            raise GitCommandError(f"Commit succeeded but no HEAD found in {path}")
        return commits[0]

    async def log(self, path: Path, limit: int = 50) -> list[CommitInfo]:
        if not await self.is_repo(path) or not await self._has_head(path):
            return []
        out = await self._run(
            ["log", f"--format={_LOG_FORMAT}", "-n", str(limit)], cwd=path
        )
        commits: list[CommitInfo] = []
        for line in out.splitlines():
            parts = line.split("\x00")
            if len(parts) != 4:
                continue
            sha, message, author, timestamp = parts
            commits.append(
                CommitInfo(
                    sha=sha,
                    message=message,
                    author=author,
                    timestamp=datetime.fromisoformat(timestamp),
                )
            )
        return commits

    async def clone(self, url: str, dest: Path, depth: int | None = None) -> None:
        args = ["clone"]
        if depth is not None:
            args += ["--depth", str(depth)]
        # `--` stops option parsing: defense-in-depth against URLs crafted to look
        # like git options (the import use case also rejects "-"-prefixed strings).
        args += ["--", url, str(dest)]
        await self._run(args, cwd=None)

    async def _has_head(self, path: Path) -> bool:
        try:
            await self._run(["rev-parse", "--verify", "-q", "HEAD"], cwd=path)
            return True
        except GitCommandError:
            return False

    async def _run(self, args: list[str], cwd: Path | None) -> str:
        """Run one git command in a worker thread and return its stdout."""
        git = shutil.which("git")
        if git is None:
            raise GitNotAvailableError(
                "The 'git' executable was not found on this host. "
                "Install git to enable version-control features."
            )
        command = [git, *_BASE_CONFIG, *args]

        def _invoke() -> subprocess.CompletedProcess[str]:
            return subprocess.run(  # noqa: S603 - fixed executable, list args
                command,
                cwd=str(cwd) if cwd is not None else None,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=_GIT_TIMEOUT_SECONDS,
            )

        try:
            result = await to_thread(_invoke)
        except subprocess.TimeoutExpired as exc:
            raise GitCommandError(
                f"git {' '.join(args)} timed out after {_GIT_TIMEOUT_SECONDS}s"
            ) from exc
        if result.returncode != 0:
            detail = (result.stdout + "\n" + result.stderr).strip()
            raise GitCommandError(f"git {' '.join(args)} failed: {detail}")
        return result.stdout
