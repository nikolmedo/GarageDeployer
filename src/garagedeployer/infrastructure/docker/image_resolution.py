"""Shared image-resolution convention for DATABASE/CACHE services.

`Service` (Phase 1) has no `image` field, so both the Docker orchestrator and the
Terraform/CDKTF adapter need the same rule for turning a service into a concrete
image reference. This module is the single source of truth for that rule so the two
adapters cannot drift apart.

Two independent rules apply here, and they must not be conflated:
- A DATABASE service with `db_type == SQLITE` is always skipped (file-based, no
  container at all) — see `is_sqlite_skip`.
- A CACHE service always defaults to `redis:7-alpine` (it can never carry a db_type,
  per the `Service` model validator) and always gets a container.
"""

from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType

DB_BASE_IMAGES: dict[DatabaseType, str | None] = {
    DatabaseType.POSTGRESQL: "postgres:16-alpine",
    DatabaseType.MYSQL: "mysql:8",
    DatabaseType.REDIS: "redis:7-alpine",
    DatabaseType.MONGODB: "mongo:7",
    DatabaseType.SQLITE: None,
}

CACHE_DEFAULT_IMAGE = "redis:7-alpine"


def is_sqlite_skip(service: Service) -> bool:
    """Return True if this service is a file-based SQLITE database (no container)."""
    return service.type == ServiceType.DATABASE and service.db_type == DatabaseType.SQLITE


def resolve_static_image(service: Service) -> str | None:
    """Return the canonical image for DATABASE/CACHE services.

    Returns None for WEB_APP/API_BACKEND/WORKER, which are resolved via registry
    pull-then-build instead of a static mapping.
    """
    if service.type == ServiceType.DATABASE:
        # db_type is guaranteed non-None here by the Service model validator.
        assert service.db_type is not None
        return DB_BASE_IMAGES[service.db_type]
    if service.type == ServiceType.CACHE:
        return CACHE_DEFAULT_IMAGE
    return None
