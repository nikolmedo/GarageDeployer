"""Port for generating, storing, and rotating secrets."""

from abc import ABC, abstractmethod


class SecretManager(ABC):
    """Boundary for secret lifecycle management."""

    @abstractmethod
    async def generate(self, length: int = 32) -> str:
        """Generate a new random secret of the given length."""
        ...

    @abstractmethod
    async def store(self, key: str, value: str) -> None:
        """Store a secret value under the given key."""
        ...

    @abstractmethod
    async def retrieve(self, key: str) -> str:
        """Retrieve the secret value stored under the given key."""
        ...

    @abstractmethod
    async def rotate(self, key: str) -> str:
        """Rotate the secret under the given key and return the new value."""
        ...

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete the secret stored under the given key."""
        ...
