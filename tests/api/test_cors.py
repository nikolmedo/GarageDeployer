"""Tests for the CORS configuration (locked-down localhost default)."""

from garagedeployer.config import Settings


def test_default_origins_are_localhost_only() -> None:
    settings = Settings(_env_file=None)
    assert settings.cors_allowed_origins == ["http://localhost:3000", "http://localhost"]


def test_allowed_origin_is_echoed(client) -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_unknown_origin_gets_no_cors_header(client) -> None:
    response = client.get("/health", headers={"Origin": "https://evil.example"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
