"""Maps domain exceptions to HTTP status codes.

Starlette resolves exception handlers by walking the raised exception's own class
MRO and returning the first registered handler it finds -- the exact class of the
raised exception always wins over any handler registered for one of its base
classes. This lets us register broad base classes at 503 (any as-yet-unforeseen
subclass of e.g. `ContainerOrchestrationError` defaults to 503) while registering
specific, more common subclasses individually at 404/400 (e.g. `BuildNotFoundError`,
a subclass of the 503-registered `BuildPipelineError`, still resolves to 404 because
it is registered explicitly). This precedence is confirmed empirically by
`tests/api/test_exception_handlers.py`, which exercises this exact base/subclass
straddle -- do not rely on it without that test passing.

422 (request validation) is deliberately NOT touched here -- it stays exclusively
FastAPI/Pydantic's own `RequestValidationError` default handling.
"""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from garagedeployer.domain.exceptions import (
    BinaryFileError,
    BuildNotFoundError,
    BuildPipelineError,
    CodeGenerationError,
    ContainerOrchestrationError,
    DatabaseNotFoundError,
    DatabaseProvisioningError,
    DeploymentNotFoundError,
    DeploymentOrchestrationError,
    DomainError,
    DuplicateDatabaseTypeError,
    FileNotInWorkspaceError,
    FileTooLargeError,
    GenerationNotFoundError,
    GenerationTimeoutError,
    InvalidGenerationContextError,
    InvalidGitUrlError,
    InvalidStatusTransitionError,
    MissingDockerfileError,
    NoBuildableServiceError,
    NothingToCommitError,
    PathTraversalError,
    ProjectNotDeployableError,
    ProjectNotFoundError,
    RegistryOperationError,
    SecretManagementError,
    SecretNotFoundError,
    SecretsDetectedError,
    ServiceNotFoundError,
    UnsupportedDatabaseTypeError,
    VersionControlError,
    WorkspaceNotFoundError,
)


def register_exception_handlers(app: FastAPI) -> None:
    """Register every domain-exception-to-HTTP-status-code mapping on the app."""
    _register_404(app)
    _register_400(app)
    _register_415(app)
    _register_503(app)
    _register_504(app)
    _register_500(app)


def _register_404(app: FastAPI) -> None:
    for exc_class in (
        ProjectNotFoundError,
        ServiceNotFoundError,
        GenerationNotFoundError,
        BuildNotFoundError,
        DeploymentNotFoundError,
        DatabaseNotFoundError,
        SecretNotFoundError,
        WorkspaceNotFoundError,
        FileNotInWorkspaceError,
    ):
        app.add_exception_handler(exc_class, _make_handler(404))


def _register_400(app: FastAPI) -> None:
    for exc_class in (
        InvalidStatusTransitionError,
        ProjectNotDeployableError,
        DuplicateDatabaseTypeError,
        InvalidGenerationContextError,
        UnsupportedDatabaseTypeError,
        PathTraversalError,
        SecretsDetectedError,
        MissingDockerfileError,
        NoBuildableServiceError,
        InvalidGitUrlError,
        NothingToCommitError,
    ):
        app.add_exception_handler(exc_class, _make_handler(400))


def _register_415(app: FastAPI) -> None:
    # Unsupported Media Type: the workspace file API is text-only and bounded.
    for exc_class in (BinaryFileError, FileTooLargeError):
        app.add_exception_handler(exc_class, _make_handler(415))


def _register_503(app: FastAPI) -> None:
    for exc_class in (
        ContainerOrchestrationError,
        RegistryOperationError,
        BuildPipelineError,
        DatabaseProvisioningError,
        SecretManagementError,
        CodeGenerationError,
        DeploymentOrchestrationError,
        # GitNotAvailableError and GitCommandError resolve here via their base;
        # NothingToCommitError (also a subclass) is explicitly registered at 400.
        VersionControlError,
    ):
        app.add_exception_handler(exc_class, _make_handler(503))


def _register_504(app: FastAPI) -> None:
    # Exact-class-wins MRO resolution: GenerationTimeoutError is a subclass of the
    # 503-registered CodeGenerationError, but its own explicit registration here
    # overrides that to 504 (Gateway Timeout) for this subclass only.
    app.add_exception_handler(GenerationTimeoutError, _make_handler(504))


def _register_500(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _make_handler(500))


def _make_handler(status_code: int) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    async def handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler
