"""Domain-layer exceptions.

These represent business-rule violations raised by domain models and services.
They must never leak infrastructure concepts (HTTP status codes, ORM errors, etc.) —
adapters (API, persistence) are responsible for translating these into their own
representations.
"""


class DomainError(Exception):
    """Base class for all domain-layer errors."""


class InvalidStatusTransitionError(DomainError):
    """Raised when a status transition is not allowed from the current state."""


class ProjectNotDeployableError(DomainError):
    """Raised when a project fails deployability validation."""


class DuplicateDatabaseTypeError(DomainError):
    """Raised when adding a second service with the same db_type."""


class ServiceNotFoundError(DomainError):
    """Raised when looking up or removing a service that isn't part of the project."""


class ContainerOrchestrationError(DomainError):
    """Base class for container-orchestration infrastructure failures."""


class NetworkCreationError(ContainerOrchestrationError):
    """Raised when creating a project's Docker network fails."""


class ImagePullError(ContainerOrchestrationError):
    """Raised when pulling a container image fails."""


class ImageBuildError(ContainerOrchestrationError):
    """Raised when building a container image fails."""


class ContainerStartError(ContainerOrchestrationError):
    """Raised when starting a service container fails."""


class ContainerStopError(ContainerOrchestrationError):
    """Raised when stopping a service container fails."""


class DeploymentNotFoundError(ContainerOrchestrationError):
    """Raised when no containers are found for a given deployment id."""


class DeploymentFailedError(ContainerOrchestrationError):
    """Raised when deploy() fails after partial provisioning; wraps the root cause."""


class RegistryOperationError(DomainError):
    """Base class for local Docker registry failures."""


class ImagePushError(RegistryOperationError):
    """Raised when pushing an image to the local registry fails."""


class CodeGenerationError(DomainError):
    """Base class for LLM-driven code generation failures."""


class LLMProviderError(CodeGenerationError):
    """Raised when all configured LLM providers fail to produce a response."""


class InvalidGenerationContextError(CodeGenerationError):
    """Raised when context passed to CodeGenerator.generate is missing required keys."""


class InvalidGeneratedCodeError(CodeGenerationError):
    """Raised when an LLM response cannot be parsed into a file-path -> content map."""


class SecretsDetectedError(CodeGenerationError):
    """Raised when generated code contains what looks like a hardcoded secret."""


class PathTraversalError(CodeGenerationError):
    """Raised when a generated file path attempts to escape its project directory."""


class MissingDockerfileError(CodeGenerationError):
    """Raised when validated generated code has no Dockerfile."""


class BuildPipelineError(DomainError):
    """Base class for Docker build pipeline failures."""


class NoBuildableServiceError(BuildPipelineError):
    """Raised when a project has no WEB_APP/API_BACKEND service to build an image for."""


class BuildNotFoundError(BuildPipelineError):
    """Raised when get_logs is called for an unknown build id (in-memory cache miss)."""


class ImagePruningError(BuildPipelineError):
    """Raised when prune_images() is called directly and image listing/removal fails."""


class ProjectNotFoundError(DomainError):
    """Raised when looking up a project by id that doesn't exist."""


class DatabaseProvisioningError(DomainError):
    """Base class for database-provisioning infrastructure failures."""


class UnsupportedDatabaseTypeError(DatabaseProvisioningError):
    """Raised when provision() is called with an unrecognized db_type."""


class DatabaseHealthCheckError(DatabaseProvisioningError):
    """Raised when a provisioned database fails to become healthy within retries."""


class DatabaseNotFoundError(DatabaseProvisioningError):
    """Raised when get_connection_string is called for an unknown/undiscoverable db_id."""


class SecretManagementError(DomainError):
    """Base class for secret-management infrastructure failures."""


class SecretNotFoundError(SecretManagementError):
    """Raised when retrieve/rotate/delete is called for an unknown secret key."""


class SecretEncryptionError(SecretManagementError):
    """Raised when a stored secret cannot be decrypted (bad key or corrupted data)."""


class DeploymentOrchestrationError(DomainError):
    """Base class for DeployProject use-case-level failures; wraps the root cause."""


class GenerationNotFoundError(CodeGenerationError):
    """Raised when a generation id is not found among a project's generations."""


class GenerationTimeoutError(CodeGenerationError):
    """Raised when code generation does not complete within its configured timeout."""


class WorkspaceError(DomainError):
    """Base class for project-workspace (working tree) failures."""


class WorkspaceNotFoundError(WorkspaceError):
    """Raised when a project has no workspace directory on disk."""


class FileNotInWorkspaceError(WorkspaceError):
    """Raised when a requested path does not exist inside a project workspace."""


class BinaryFileError(WorkspaceError):
    """Raised when reading a workspace file that is not valid UTF-8 text."""


class FileTooLargeError(WorkspaceError):
    """Raised when reading a workspace file above the configured size cap."""


class VersionControlError(DomainError):
    """Base class for version-control infrastructure failures."""


class GitNotAvailableError(VersionControlError):
    """Raised when the `git` executable cannot be found on the host."""


class GitCommandError(VersionControlError):
    """Raised when a git command exits with a non-zero status."""


class NothingToCommitError(VersionControlError):
    """Raised when a commit is requested but the working tree has no changes."""


class InvalidGitUrlError(DomainError):
    """Raised when an import URL is not an acceptable https:// git remote."""
