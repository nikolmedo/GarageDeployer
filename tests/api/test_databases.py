"""Tests for /api/v1/databases and /api/v1/projects/{project_id}/databases routes."""

from unittest.mock import AsyncMock
from uuid import uuid4

from garagedeployer.api.dependencies import (
    get_add_database_use_case,
    get_monitor_project_use_case,
    get_remove_database_use_case,
)
from garagedeployer.api.main import app
from garagedeployer.domain.exceptions import DatabaseNotFoundError
from garagedeployer.domain.models.service import DatabaseType, Service, ServiceType


def test_provision_database_returns_201(client) -> None:
    project_id = uuid4()
    service = Service(
        name="db-postgresql", type=ServiceType.DATABASE, db_type=DatabaseType.POSTGRESQL
    )
    use_case = AsyncMock()
    use_case.execute.return_value = service
    app.dependency_overrides[get_add_database_use_case] = lambda: use_case

    response = client.post(
        f"/api/v1/projects/{project_id}/databases", json={"db_type": "postgresql"}
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(service.id)
    use_case.execute.assert_awaited_once_with(project_id, "postgresql")


def test_get_connection_string_returns_200(client) -> None:
    db_id = uuid4()
    use_case = AsyncMock()
    use_case.get_connection_string.return_value = "postgresql://user:pass@host:5432/db"
    app.dependency_overrides[get_monitor_project_use_case] = lambda: use_case

    response = client.get(f"/api/v1/databases/{db_id}/connection-string")

    assert response.status_code == 200
    assert response.json() == {"connection_string": "postgresql://user:pass@host:5432/db"}


def test_deprovision_database_returns_204(client) -> None:
    db_id = uuid4()
    use_case = AsyncMock()
    app.dependency_overrides[get_remove_database_use_case] = lambda: use_case

    response = client.delete(f"/api/v1/databases/{db_id}")

    assert response.status_code == 204
    use_case.execute.assert_awaited_once_with(db_id)


def test_deprovision_unknown_database_returns_404(client) -> None:
    db_id = uuid4()
    use_case = AsyncMock()
    use_case.execute.side_effect = DatabaseNotFoundError(f"No database found with id {db_id}")
    app.dependency_overrides[get_remove_database_use_case] = lambda: use_case

    response = client.delete(f"/api/v1/databases/{db_id}")

    assert response.status_code == 404
