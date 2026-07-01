"""Unit tests for LocalDockerRegistry. Mocks DockerClient entirely -- never touches
real Docker or a real registry."""

from unittest.mock import AsyncMock
from uuid import uuid4

import docker.errors as docker_errors
import pytest

from garagedeployer.domain.exceptions import ImagePullError, ImagePushError
from garagedeployer.infrastructure.docker.registry import LocalDockerRegistry


def _mock_client() -> AsyncMock:
    return AsyncMock()


def test_repository_for_builds_expected_ref_string() -> None:
    client = _mock_client()
    registry = LocalDockerRegistry(client, host="localhost", port=5000)
    project_id = uuid4()

    result = registry.repository_for(project_id, "web")

    assert result == f"localhost:5000/{project_id}/web"


async def test_push_tags_and_pushes_then_returns_ref() -> None:
    client = _mock_client()
    registry = LocalDockerRegistry(client, host="localhost", port=5000)
    project_id = uuid4()
    image = object()

    result = await registry.push(image, project_id, "web", tag="latest")

    expected_repo = f"localhost:5000/{project_id}/web"
    client.tag_image.assert_awaited_once_with(image, expected_repo, "latest")
    client.push_image.assert_awaited_once_with(expected_repo, "latest")
    assert result == f"{expected_repo}:latest"


async def test_push_wraps_error_as_image_push_error() -> None:
    client = _mock_client()
    client.tag_image.side_effect = docker_errors.APIError("boom")
    registry = LocalDockerRegistry(client)
    project_id = uuid4()

    with pytest.raises(ImagePushError):
        await registry.push(object(), project_id, "web")


async def test_pull_returns_image_on_success() -> None:
    client = _mock_client()
    client.pull_image.return_value = "image-obj"
    registry = LocalDockerRegistry(client, host="localhost", port=5000)
    project_id = uuid4()

    result = await registry.pull(project_id, "web", tag="latest")

    expected_repo = f"localhost:5000/{project_id}/web"
    client.pull_image.assert_awaited_once_with(expected_repo, "latest")
    assert result == "image-obj"


async def test_pull_wraps_not_found_as_image_pull_error() -> None:
    client = _mock_client()
    client.pull_image.side_effect = docker_errors.NotFound("missing")
    registry = LocalDockerRegistry(client)
    project_id = uuid4()

    with pytest.raises(ImagePullError):
        await registry.pull(project_id, "web")
