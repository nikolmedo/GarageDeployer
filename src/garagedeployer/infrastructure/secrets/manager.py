"""Fernet-based implementation of the SecretManager port.

Secrets are stored at rest as a single encrypted-value-per-key JSON file. Every
operation reads the whole file, mutates it, and writes it back under an
`asyncio.Lock` to keep concurrent callers within a single process from racing each
other; this is not a multi-process-safe store, which is fine for a single-node
garage deployer.
"""

import asyncio
import base64
import hashlib
import json
import secrets
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from garagedeployer.domain.exceptions import SecretEncryptionError, SecretNotFoundError
from garagedeployer.domain.ports.secret_manager import SecretManager


def derive_fernet_key(secret_key: str) -> bytes:
    """Derive a valid 32-byte urlsafe-base64 Fernet key from an arbitrary secret string."""
    return base64.urlsafe_b64encode(hashlib.sha256(secret_key.encode("utf-8")).digest())


class DockerSecretManager(SecretManager):
    """Encrypts secrets at rest with Fernet and persists them to a local JSON file."""

    def __init__(
        self, fernet_key: bytes, storage_path: Path = Path("data/secrets.enc.json")
    ) -> None:
        self._fernet = Fernet(fernet_key)
        self._storage_path = storage_path
        self._lock = asyncio.Lock()

    async def generate(self, length: int = 32) -> str:
        """Generate a new random urlsafe secret of the given length."""
        return secrets.token_urlsafe(length)

    async def store(self, key: str, value: str) -> None:
        """Encrypt and persist a secret value under the given key."""
        async with self._lock:
            data = await self._read_all()
            data[key] = self._fernet.encrypt(value.encode("utf-8")).decode("utf-8")
            await self._write_all(data)

    async def retrieve(self, key: str) -> str:
        """Decrypt and return the secret value stored under the given key."""
        async with self._lock:
            data = await self._read_all()
            if key not in data:
                raise SecretNotFoundError(f"No secret found for key {key!r}")
            try:
                return self._fernet.decrypt(data[key].encode("utf-8")).decode("utf-8")
            except InvalidToken as exc:
                raise SecretEncryptionError(f"Failed to decrypt secret {key!r}") from exc

    async def rotate(self, key: str) -> str:
        """Replace the secret under the given key with a brand new value and return it.

        This is a genuine rotation (a new plaintext value), not a re-encryption of the
        existing value under a new key.
        """
        async with self._lock:
            data = await self._read_all()
            if key not in data:
                raise SecretNotFoundError(f"No secret found for key {key!r}")
            new_value = secrets.token_urlsafe(32)
            data[key] = self._fernet.encrypt(new_value.encode("utf-8")).decode("utf-8")
            await self._write_all(data)
            return new_value

    async def delete(self, key: str) -> None:
        """Delete the secret stored under the given key."""
        async with self._lock:
            data = await self._read_all()
            if key not in data:
                raise SecretNotFoundError(f"No secret found for key {key!r}")
            del data[key]
            await self._write_all(data)

    async def _read_all(self) -> dict[str, str]:
        def _read() -> dict[str, str]:
            if not self._storage_path.exists():
                return {}
            content: dict[str, str] = json.loads(self._storage_path.read_text())
            return content

        return await asyncio.to_thread(_read)

    async def _write_all(self, data: dict[str, str]) -> None:
        def _write() -> None:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(json.dumps(data))

        await asyncio.to_thread(_write)
