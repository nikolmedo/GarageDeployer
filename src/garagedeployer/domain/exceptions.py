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
