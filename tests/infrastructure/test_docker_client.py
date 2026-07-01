"""Unit tests for the thin async docker-py wrapper.

`DockerClient` has no domain logic — these tests only verify that each method
delegates to the expected docker-py call (via `asyncio.to_thread`) with the expected
arguments, and returns whatever docker-py returned.
"""

from unittest.mock import MagicMock

from garagedeployer.infrastructure.docker.client import DockerClient


def _client_with_mock() -> tuple[DockerClient, MagicMock]:
    mock = MagicMock()
    return DockerClient(client=mock), mock


async def test_create_network_delegates_to_networks_create() -> None:
    client, mock = _client_with_mock()
    mock.networks.create.return_value = "network-obj"

    result = await client.create_network("gd-net-1", driver="bridge", labels={"a": "b"})

    mock.networks.create.assert_called_once_with("gd-net-1", driver="bridge", labels={"a": "b"})
    assert result == "network-obj"


async def test_list_networks_delegates_to_networks_list() -> None:
    client, mock = _client_with_mock()
    mock.networks.list.return_value = ["net-a", "net-b"]

    result = await client.list_networks(filters={"label": "x=y"})

    mock.networks.list.assert_called_once_with(filters={"label": "x=y"})
    assert result == ["net-a", "net-b"]


async def test_pull_image_delegates_to_images_pull() -> None:
    client, mock = _client_with_mock()
    mock.images.pull.return_value = "image-obj"

    result = await client.pull_image("repo/image", tag="1.0")

    mock.images.pull.assert_called_once_with("repo/image", tag="1.0")
    assert result == "image-obj"


async def test_build_image_delegates_to_images_build() -> None:
    client, mock = _client_with_mock()
    mock.images.build.return_value = ("image-obj", ["log line"])

    result = await client.build_image("/path/to/build", "repo/image", dockerfile="Dockerfile")

    mock.images.build.assert_called_once_with(
        path="/path/to/build", tag="repo/image", dockerfile="Dockerfile"
    )
    assert result == ("image-obj", ["log line"])


async def test_run_container_delegates_to_containers_run() -> None:
    client, mock = _client_with_mock()
    mock.containers.run.return_value = "container-obj"

    result = await client.run_container("repo/image", name="gd-container", detach=True)

    mock.containers.run.assert_called_once_with("repo/image", name="gd-container", detach=True)
    assert result == "container-obj"


async def test_list_containers_delegates_to_containers_list() -> None:
    client, mock = _client_with_mock()
    mock.containers.list.return_value = ["c1", "c2"]

    result = await client.list_containers(filters={"label": "x=y"}, all=True)

    mock.containers.list.assert_called_once_with(filters={"label": "x=y"}, all=True)
    assert result == ["c1", "c2"]


async def test_stop_container_calls_stop_on_container() -> None:
    client, _mock = _client_with_mock()
    container = MagicMock()

    await client.stop_container(container)

    container.stop.assert_called_once_with()


async def test_remove_container_calls_remove_with_force() -> None:
    client, _mock = _client_with_mock()
    container = MagicMock()

    await client.remove_container(container, force=True)

    container.remove.assert_called_once_with(force=True)


async def test_reload_container_calls_reload_on_container() -> None:
    client, _mock = _client_with_mock()
    container = MagicMock()

    await client.reload_container(container)

    container.reload.assert_called_once_with()


async def test_tag_image_calls_tag_on_image() -> None:
    client, _mock = _client_with_mock()
    image = MagicMock()
    image.tag.return_value = True

    result = await client.tag_image(image, "repo/image", tag="latest")

    image.tag.assert_called_once_with("repo/image", tag="latest")
    assert result is True


async def test_push_image_delegates_to_images_push() -> None:
    client, mock = _client_with_mock()
    mock.images.push.return_value = "push-output"

    result = await client.push_image("repo/image", tag="latest")

    mock.images.push.assert_called_once_with("repo/image", tag="latest")
    assert result == "push-output"


async def test_build_image_with_logs_drains_stream_into_lines() -> None:
    client, mock = _client_with_mock()
    mock.images.build.return_value = (
        "image-obj",
        [{"stream": "Step 1/2\n"}, {"stream": ""}],
    )

    image, lines = await client.build_image_with_logs(
        "/path/to/build", "repo/image", labels={"a": "b"}
    )

    mock.images.build.assert_called_once_with(
        path="/path/to/build", tag="repo/image", dockerfile="Dockerfile", labels={"a": "b"}, rm=True
    )
    assert image == "image-obj"
    assert lines == ["Step 1/2"]


async def test_list_images_delegates_to_images_list() -> None:
    client, mock = _client_with_mock()
    mock.images.list.return_value = ["img-a", "img-b"]

    result = await client.list_images(filters={"label": "x=y"})

    mock.images.list.assert_called_once_with(filters={"label": "x=y"})
    assert result == ["img-a", "img-b"]


async def test_remove_image_delegates_to_images_remove() -> None:
    client, mock = _client_with_mock()

    await client.remove_image("sha256:abc", force=True)

    mock.images.remove.assert_called_once_with("sha256:abc", force=True)


async def test_exec_run_delegates_to_container_exec_run() -> None:
    client, _mock = _client_with_mock()
    container = MagicMock()
    container.exec_run.return_value = "exec-result"

    result = await client.exec_run(container, ["echo", "hi"])

    container.exec_run.assert_called_once_with(["echo", "hi"])
    assert result == "exec-result"
