"""Internal LLM provider abstraction."""

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Internal provider abstraction — not a domain port. Lets the code generator
    adapter swap LLM backends without caring which is active.
    """

    @abstractmethod
    async def complete(self, system_prompt: str, user_prompt: str, *, max_tokens: int) -> str:
        """Return the full buffered text response for a single-turn completion."""
        ...
