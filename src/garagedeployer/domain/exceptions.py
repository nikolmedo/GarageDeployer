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
