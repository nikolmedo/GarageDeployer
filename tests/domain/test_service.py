import pytest
from pydantic import ValidationError

from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType


def test_database_service_requires_db_type() -> None:
    with pytest.raises(ValidationError):
        Service(name="db", type=ServiceType.DATABASE)


def test_non_database_service_must_not_have_db_type() -> None:
    with pytest.raises(ValidationError):
        Service(name="web", type=ServiceType.WEB_APP, db_type=DatabaseType.POSTGRESQL)


def test_database_service_with_db_type_succeeds() -> None:
    service = Service(name="db", type=ServiceType.DATABASE, db_type=DatabaseType.POSTGRESQL)

    assert service.db_type == DatabaseType.POSTGRESQL


def test_default_collections_are_empty() -> None:
    service = Service(name="web", type=ServiceType.WEB_APP)

    assert service.port_mapping == {}
    assert service.env_vars == {}
    assert service.volumes == []
