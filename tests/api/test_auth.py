"""Auth tests for Phase 8, Part A.

Behavior empirically verified against this FastAPI/Starlette version:
- HTTP routes: `require_api_key` raising HTTPException(401) yields a 401 response.
- WebSocket routes: `require_api_key_ws` raising HTTPException(401) causes
  `websocket_connect` to raise `WebSocketDenialResponse` (a 401 denial handshake),
  rather than opening then closing.
"""

from base64 import b64encode
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from starlette.testclient import WebSocketDenialResponse

from garagedeployer.api.dependencies import (
    get_list_projects_use_case,
    get_monitor_project_use_case,
)
from garagedeployer.api.main import app
from garagedeployer.config import Settings, get_settings
from garagedeployer.domain.models.build import Build, BuildStatus
from garagedeployer.domain.models.deployment import Deployment, DeploymentStatus


def _override_list_projects() -> None:
    use_case = AsyncMock()
    use_case.execute.return_value = []
    app.dependency_overrides[get_list_projects_use_case] = lambda: use_case


def _set_settings(**kwargs: object) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(**kwargs)  # type: ignore[arg-type]


# --- auth OFF (default) is a true no-op -------------------------------------------


def test_no_auth_configured_protected_route_succeeds(client) -> None:
    _override_list_projects()
    response = client.get("/api/v1/projects")
    assert response.status_code == 200


# --- Bearer API key ----------------------------------------------------------------


def test_api_key_configured_missing_header_returns_401(client) -> None:
    _override_list_projects()
    _set_settings(api_key="testkey123")
    response = client.get("/api/v1/projects")
    assert response.status_code == 401


def test_api_key_configured_wrong_key_returns_401(client) -> None:
    _override_list_projects()
    _set_settings(api_key="testkey123")
    response = client.get("/api/v1/projects", headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401


def test_api_key_configured_correct_key_returns_200(client) -> None:
    _override_list_projects()
    _set_settings(api_key="testkey123")
    response = client.get(
        "/api/v1/projects", headers={"Authorization": "Bearer testkey123"}
    )
    assert response.status_code == 200


# --- HTTP Basic auth ---------------------------------------------------------------


def test_basic_auth_configured_correct_credentials_returns_200(client) -> None:
    _override_list_projects()
    _set_settings(basic_auth_username="admin", basic_auth_password="secret")
    response = client.get("/api/v1/projects", auth=("admin", "secret"))
    assert response.status_code == 200


def test_basic_auth_configured_wrong_credentials_returns_401(client) -> None:
    _override_list_projects()
    _set_settings(basic_auth_username="admin", basic_auth_password="secret")
    response = client.get("/api/v1/projects", auth=("admin", "nope"))
    assert response.status_code == 401


# --- /health stays public even with auth on ----------------------------------------


def test_health_endpoints_public_when_auth_enabled(client) -> None:
    _set_settings(api_key="testkey123")
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/system/health").status_code == 200


# --- WebSocket auth via ?api_key= query param --------------------------------------


def _override_monitor_for_build() -> None:
    monitor = AsyncMock()
    build = Build(project_id=uuid4(), name="x", status=BuildStatus.SUCCESS)
    build.append_log("done")
    monitor.get_build_status.return_value = build
    app.dependency_overrides[get_monitor_project_use_case] = lambda: monitor


def _override_monitor_for_deployment() -> None:
    monitor = AsyncMock()
    monitor.get_deployment_status.return_value = Deployment(
        project_id=uuid4(), name="x", status=DeploymentStatus.RUNNING
    )
    app.dependency_overrides[get_monitor_project_use_case] = lambda: monitor


def test_build_logs_ws_wrong_key_is_denied(client) -> None:
    _set_settings(api_key="wskey")
    _override_monitor_for_build()
    pid, bid = uuid4(), uuid4()
    with pytest.raises(WebSocketDenialResponse):
        with client.websocket_connect(
            f"/api/v1/projects/{pid}/builds/{bid}/logs?api_key=wrong"
        ):
            pass


def test_build_logs_ws_correct_key_connects(client) -> None:
    _set_settings(api_key="wskey")
    _override_monitor_for_build()
    pid, bid = uuid4(), uuid4()
    with client.websocket_connect(
        f"/api/v1/projects/{pid}/builds/{bid}/logs?api_key=wskey"
    ) as ws:
        assert ws.receive_text() == "done"
        assert ws.receive_json() == {"event": "complete", "status": "success"}


def test_deployment_status_ws_wrong_key_is_denied(client) -> None:
    _set_settings(api_key="wskey")
    _override_monitor_for_deployment()
    did = uuid4()
    with pytest.raises(WebSocketDenialResponse):
        with client.websocket_connect(f"/api/v1/deployments/{did}/status?api_key=wrong"):
            pass


def test_deployment_status_ws_correct_key_connects(client) -> None:
    _set_settings(api_key="wskey")
    _override_monitor_for_deployment()
    did = uuid4()
    with client.websocket_connect(
        f"/api/v1/deployments/{did}/status?api_key=wskey"
    ) as ws:
        payload = ws.receive_json()
        assert payload["status"] == "running"


# --- WebSocket auth via Authorization header (Bearer / Basic) -----------------------


def _basic_header(username: str, password: str) -> dict[str, str]:
    token = b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def test_ws_basic_only_config_no_credentials_is_denied(client) -> None:
    _set_settings(basic_auth_username="admin", basic_auth_password="secret")
    _override_monitor_for_build()
    pid, bid = uuid4(), uuid4()
    with pytest.raises(WebSocketDenialResponse):
        with client.websocket_connect(f"/api/v1/projects/{pid}/builds/{bid}/logs"):
            pass


def test_ws_basic_only_config_correct_basic_header_connects(client) -> None:
    _set_settings(basic_auth_username="admin", basic_auth_password="secret")
    _override_monitor_for_build()
    pid, bid = uuid4(), uuid4()
    with client.websocket_connect(
        f"/api/v1/projects/{pid}/builds/{bid}/logs",
        headers=_basic_header("admin", "secret"),
    ) as ws:
        assert ws.receive_text() == "done"


def test_ws_basic_only_config_wrong_basic_password_is_denied(client) -> None:
    _set_settings(basic_auth_username="admin", basic_auth_password="secret")
    _override_monitor_for_build()
    pid, bid = uuid4(), uuid4()
    with pytest.raises(WebSocketDenialResponse):
        with client.websocket_connect(
            f"/api/v1/projects/{pid}/builds/{bid}/logs",
            headers=_basic_header("admin", "nope"),
        ):
            pass


def test_ws_malformed_basic_header_is_denied(client) -> None:
    _set_settings(basic_auth_username="admin", basic_auth_password="secret")
    _override_monitor_for_build()
    pid, bid = uuid4(), uuid4()
    with pytest.raises(WebSocketDenialResponse):
        with client.websocket_connect(
            f"/api/v1/projects/{pid}/builds/{bid}/logs",
            headers={"Authorization": "Basic not-base64!!"},
        ):
            pass


def test_ws_bearer_header_connects_without_query_param(client) -> None:
    _set_settings(api_key="wskey")
    _override_monitor_for_deployment()
    did = uuid4()
    with client.websocket_connect(
        f"/api/v1/deployments/{did}/status",
        headers={"Authorization": "Bearer wskey"},
    ) as ws:
        payload = ws.receive_json()
        assert payload["status"] == "running"
