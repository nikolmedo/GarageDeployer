"""Port for LLM-driven code generation."""

from abc import ABC, abstractmethod
from typing import Any

from garagedeployer.domain.models.generation import Generation


class CodeGenerator(ABC):
    """Boundary for generating and iterating on code via an LLM."""

    @abstractmethod
    async def generate(self, prompt: str, context: dict[str, Any]) -> Generation:
        """Generate code from a natural language prompt and supporting context."""
        ...

    @abstractmethod
    async def iterate(self, feedback: str, current: Generation) -> Generation:
        """Refine an existing generation based on user feedback."""
        ...
