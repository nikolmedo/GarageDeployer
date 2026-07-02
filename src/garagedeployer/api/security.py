"""API-layer authentication (Phase 8, Part A).

Auth is a cross-cutting API concern, not a domain concept: there is no domain
exception for it. When no credentials are configured in `Settings`, every guard is
a no-op (early return), so the API behaves exactly as it did pre-Phase-8.

Two credential kinds are supported for HTTP routes: a Bearer API key
(`Authorization: Bearer <key>`) and HTTP Basic. WebSocket routes can only use the
API key, passed as a `?api_key=` query parameter (see `require_api_key_ws`).
"""

import secrets

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBasic,
    HTTPBasicCredentials,
    HTTPBearer,
)

from garagedeployer.config import Settings, get_settings

_bearer = HTTPBearer(auto_error=False)
_basic = HTTPBasic(auto_error=False)


def _auth_enabled(settings: Settings) -> bool:
    return settings.api_key is not None or settings.basic_auth_username is not None


async def require_api_key(
    settings: Settings = Depends(get_settings),
    bearer: HTTPAuthorizationCredentials | None = Depends(_bearer),
    basic: HTTPBasicCredentials | None = Depends(_basic),
) -> None:
    """Guard HTTP routes: accept a Bearer API key or HTTP Basic credentials."""
    if not _auth_enabled(settings):
        return
    if bearer is not None and settings.api_key is not None:
        if secrets.compare_digest(bearer.credentials, settings.api_key):
            return
    if basic is not None and settings.basic_auth_username is not None:
        user_ok = secrets.compare_digest(basic.username, settings.basic_auth_username)
        pass_ok = secrets.compare_digest(basic.password, settings.basic_auth_password or "")
        if user_ok and pass_ok:
            return
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")


async def require_api_key_ws(
    api_key: str | None = Query(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """WebSocket variant: browsers cannot set Authorization headers on
    `new WebSocket(url)`, so the key is accepted as a `?api_key=` query parameter
    here specifically -- a deliberate, narrower-scope exception to the Bearer-header
    convention used everywhere else.

    Note: this validates ONLY the API key, never Basic auth. A WS connection when
    ONLY Basic auth is configured (no api_key) will always 401. This is an accepted,
    documented edge case.
    """
    if not _auth_enabled(settings):
        return
    if (
        settings.api_key is not None
        and api_key is not None
        and secrets.compare_digest(api_key, settings.api_key)
    ):
        return
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
