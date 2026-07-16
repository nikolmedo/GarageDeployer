"""Tests for the GitHub-releases update checker."""

import json

import httpx
import pytest

from garagedeployer.infrastructure.updates.checker import (
    UpdateChecker,
    UpdateCheckError,
    parse_version,
)


def _transport_returning(status_code: int, payload: dict | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/owner/repo/releases/latest"
        content = json.dumps(payload) if payload is not None else ""
        return httpx.Response(status_code, content=content)

    return httpx.MockTransport(handler)


def _checker(transport: httpx.MockTransport, current: str = "0.1.0") -> UpdateChecker:
    return UpdateChecker(repo="owner/repo", current_version=current, transport=transport)


async def test_newer_release_reports_update_available() -> None:
    transport = _transport_returning(
        200,
        {
            "tag_name": "v0.2.0",
            "html_url": "https://github.com/owner/repo/releases/tag/v0.2.0",
            "body": "Changelog",
        },
    )

    result = await _checker(transport).check()

    assert result.update_available is True
    assert result.current_version == "0.1.0"
    assert result.latest_version == "0.2.0"
    assert result.release_url == "https://github.com/owner/repo/releases/tag/v0.2.0"
    assert result.release_notes == "Changelog"


async def test_same_version_reports_up_to_date() -> None:
    transport = _transport_returning(200, {"tag_name": "v0.1.0"})

    result = await _checker(transport).check()

    assert result.update_available is False
    assert result.latest_version == "0.1.0"


async def test_older_release_reports_up_to_date() -> None:
    transport = _transport_returning(200, {"tag_name": "v0.0.9"})

    result = await _checker(transport).check()

    assert result.update_available is False


async def test_no_releases_yet_returns_none_latest() -> None:
    # GitHub returns 404 for releases/latest when a repo has no published releases.
    transport = _transport_returning(404)

    result = await _checker(transport).check()

    assert result.update_available is False
    assert result.latest_version is None
    assert result.release_url is None


async def test_unexpected_status_raises() -> None:
    transport = _transport_returning(500)

    with pytest.raises(UpdateCheckError):
        await _checker(transport).check()


async def test_missing_tag_name_raises() -> None:
    transport = _transport_returning(200, {"html_url": "https://example.invalid"})

    with pytest.raises(UpdateCheckError):
        await _checker(transport).check()


async def test_network_error_raises_update_check_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom")

    with pytest.raises(UpdateCheckError):
        await _checker(httpx.MockTransport(handler)).check()


def test_parse_version_handles_prefixes_and_suffixes() -> None:
    assert parse_version("v1.2.3") == (1, 2, 3)
    assert parse_version("1.2.3") == (1, 2, 3)
    assert parse_version("1.2.3-rc1") == (1, 2, 3)
    assert parse_version("weird") == (0,)


async def test_longer_version_tuple_compares_correctly() -> None:
    # 0.1.0.1 is newer than 0.1.0 -- padding must not truncate extra segments.
    transport = _transport_returning(200, {"tag_name": "v0.1.0.1"})

    result = await _checker(transport).check()

    assert result.update_available is True
