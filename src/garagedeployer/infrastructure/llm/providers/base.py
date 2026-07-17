"""Internal LLM provider abstraction."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class LLMProvider(ABC):
    """Internal provider abstraction — not a domain port. Lets the code generator
    adapter swap LLM backends without caring which is active.
    """

    @abstractmethod
    async def complete(self, system_prompt: str, user_prompt: str, *, max_tokens: int) -> str:
        """Return the full buffered text response for a single-turn completion."""
        ...

    async def stream(
        self, system_prompt: str, user_prompt: str, *, max_tokens: int
    ) -> AsyncIterator[str]:
        """Yield the response text as it is produced (Phase 5b live generation).

        Default implementation: buffer via `complete()` and yield the whole
        response as a single chunk. Providers without native streaming support
        (e.g. `OpenAICompatProvider`) inherit this and need no change -- callers
        get correct, just non-progressive, behavior. Providers with native
        streaming (e.g. `AnthropicProvider`) override this to yield real deltas.
        """
        yield await self.complete(system_prompt, user_prompt, max_tokens=max_tokens)
