"""API-layer authentication (Phase 8, Part A).

Auth is a cross-cutting API concern, not a domain concept: there is no domain
exception for it. When no credentials are configured in `Settings`, every guard is
a no-op (early return), so the API behaves exactly as it did pre-Phase-8.

Two credential kinds are supported for HTTP routes: a Bearer API key
(`Authorization: Bearer <key>`) and HTTP Basic. WebSocket routes accept the API key
as a `?api_key=` query parameter (for browsers, which cannot set headers on
`new WebSocket(url)`) or an `Authorization` header (Bearer or Basic) for
non-browser clients (see `require_api_key_ws`).
"""

import base64
import binascii
import secrets

from fastapi import Depends, Header, HTTPException, Query, status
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


def _basic_header_ok(credentials_b64: str, settings: Settings) -> bool:
    """Validate a Basic credentials payload (base64 "user:pass") from a raw header."""
    if settings.basic_auth_username is None:
        return False
    try:
        decoded = base64.b64decode(credentials_b64, validate=True).decode()
        username, _, password = decoded.partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return False
    user_ok = secrets.compare_digest(username, settings.basic_auth_username)
    pass_ok = secrets.compare_digest(password, settings.basic_auth_password or "")
    return user_ok and pass_ok


async def require_api_key_ws(
    api_key: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """WebSocket variant of `require_api_key`.

    Browsers cannot set Authorization headers on `new WebSocket(url)`, so the API
    key is accepted as a `?api_key=` query parameter -- a deliberate, narrower-scope
    exception to the Bearer-header convention used everywhere else. Non-browser
    clients (and reverse proxies) may instead send an `Authorization` header, either
    `Bearer <api_key>` or `Basic <base64 user:pass>` -- the latter makes WS usable
    when ONLY Basic auth is configured.

    The raw header is parsed by hand because FastAPI's HTTPBearer/HTTPBasic security
    classes are Request-bound and unusable in WebSocket dependencies. Basic
    credentials are never accepted via query parameters -- they would leak into
    access logs.
    """
    if not _auth_enabled(settings):
        return
    if (
        settings.api_key is not None
        and api_key is not None
        and secrets.compare_digest(api_key, settings.api_key)
    ):
        return
    if authorization is not None:
        scheme, _, credentials = authorization.partition(" ")
        credentials = credentials.strip()
        if (
            scheme.lower() == "bearer"
            and settings.api_key is not None
            and credentials
            and secrets.compare_digest(credentials, settings.api_key)
        ):
            return
        if scheme.lower() == "basic" and _basic_header_ok(credentials, settings):
            return
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
