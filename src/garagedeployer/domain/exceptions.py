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


class TerraformOperationError(DomainError):
    """Base class for Terraform/CDKTF infrastructure failures."""


class TerraformSynthesisError(TerraformOperationError):
    """Raised when generating (synthesizing) a project's CDKTF stack fails."""


class TerraformApplyError(TerraformOperationError):
    """Raised when applying a project's Terraform stack fails."""


class TerraformPlanError(TerraformOperationError):
    """Raised when planning a project's Terraform stack fails."""


class TerraformDestroyError(TerraformOperationError):
    """Raised when destroying a project's Terraform stack fails."""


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
