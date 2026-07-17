"""Use case: import an existing git repository as a new project."""

import logging

from garagedeployer.domain.exceptions import InvalidGitUrlError
from garagedeployer.domain.models.project import Project
from garagedeployer.domain.models.service import Service, ServiceType
from garagedeployer.domain.ports.repository import ProjectRepository
from garagedeployer.domain.ports.version_control import VersionControl
from garagedeployer.domain.ports.workspace import Workspace
from garagedeployer.domain.services.app_factory import AppFactory

logger = logging.getLogger(__name__)

_CLONE_DEPTH = 1


def _validate_git_url(git_url: str) -> None:
    """Accept only https:// remotes (argument-injection and SSRF-adjacent guard).

    Rejects `file://` URLs, local paths, and anything starting with "-" (which
    git would otherwise parse as an option). scp-style/ssh remotes are out of
    scope for the MVP (credential management is a separate design).
    """
    stripped = git_url.strip()
    if not stripped or stripped.startswith("-"):
        raise InvalidGitUrlError(f"Invalid git URL: {git_url!r}")
    if not stripped.lower().startswith("https://"):
        raise InvalidGitUrlError(
            f"Only https:// git URLs are supported, got: {git_url!r}"
        )


class ImportProject:
    """Creates a project whose workspace is a shallow clone of a git remote.

    Deliberately creates NO Generation (D7): stuffing a cloned repo into
    `result_code` would bloat SQLite and lie about provenance. The workspace is
    the project's source of truth; builds use the workspace-only path.
    """

    def __init__(
        self,
        project_repository: ProjectRepository,
        workspace: Workspace,
        version_control: VersionControl,
    ) -> None:
        self._project_repository = project_repository
        self._workspace = workspace
        self._version_control = version_control

    async def execute(self, name: str, git_url: str) -> Project:
        """Validate the URL, clone into a fresh workspace, then persist the project.

        The project is only saved after a successful clone, and a failed clone's
        partial workspace directory is removed -- no orphans either way.
        """
        _validate_git_url(git_url)

        project = AppFactory.create_new_project(name)
        project.add_service(Service(name="web", type=ServiceType.WEB_APP))

        dest = self._workspace.root(project.id)
        try:
            await self._version_control.clone(git_url.strip(), dest, depth=_CLONE_DEPTH)
        except Exception:
            try:
                await self._workspace.remove(project.id)
            except Exception:
                logger.exception(
                    "Failed to clean up workspace for aborted import %s", project.id
                )
            raise

        await self._project_repository.save(project)
        return project
