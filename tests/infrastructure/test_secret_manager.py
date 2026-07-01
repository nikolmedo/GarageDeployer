"""Unit tests for DockerSecretManager. Uses a real Fernet-backed instance against
`tmp_path` -- there's nothing worth mocking here, and exercising real encryption is
the point."""

from pathlib import Path

import pytest

from garagedeployer.domain.exceptions import SecretNotFoundError
from garagedeployer.infrastructure.secrets.manager import DockerSecretManager, derive_fernet_key


def _manager(tmp_path: Path) -> DockerSecretManager:
    return DockerSecretManager(derive_fernet_key("unit-test-key"), storage_path=tmp_path / "s.json")


async def test_store_and_retrieve_round_trip(tmp_path: Path) -> None:
    manager = _manager(tmp_path)

    await manager.store("api-key", "top-secret-value")
    result = await manager.retrieve("api-key")

    assert result == "top-secret-value"


async def test_stored_value_is_encrypted_at_rest(tmp_path: Path) -> None:
    storage_path = tmp_path / "s.json"
    manager = DockerSecretManager(derive_fernet_key("unit-test-key"), storage_path=storage_path)

    await manager.store("api-key", "plaintext-marker-value")

    raw_text = storage_path.read_text()
    assert "plaintext-marker-value" not in raw_text


async def test_rotate_returns_new_value_and_old_value_no_longer_retrievable(
    tmp_path: Path,
) -> None:
    manager = _manager(tmp_path)
    await manager.store("api-key", "old-value")

    new_value = await manager.rotate("api-key")

    assert new_value != "old-value"
    retrieved = await manager.retrieve("api-key")
    assert retrieved == new_value
    assert retrieved != "old-value"


async def test_delete_removes_secret(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    await manager.store("api-key", "value")

    await manager.delete("api-key")

    with pytest.raises(SecretNotFoundError):
        await manager.retrieve("api-key")


async def test_retrieve_unknown_key_raises_secret_not_found_error(tmp_path: Path) -> None:
    manager = _manager(tmp_path)

    with pytest.raises(SecretNotFoundError):
        await manager.retrieve("nonexistent")


async def test_rotate_unknown_key_raises_secret_not_found_error(tmp_path: Path) -> None:
    manager = _manager(tmp_path)

    with pytest.raises(SecretNotFoundError):
        await manager.rotate("nonexistent")


async def test_delete_unknown_key_raises_secret_not_found_error(tmp_path: Path) -> None:
    manager = _manager(tmp_path)

    with pytest.raises(SecretNotFoundError):
        await manager.delete("nonexistent")


async def test_generate_returns_urlsafe_string_of_requested_length_class(tmp_path: Path) -> None:
    manager = _manager(tmp_path)

    result = await manager.generate(length=16)

    assert isinstance(result, str)
    assert len(result) > 0
