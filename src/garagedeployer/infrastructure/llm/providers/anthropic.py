"""Anthropic LLM provider — uses the native async Anthropic SDK client.

Unlike the Docker adapters, this provider does NOT need `asyncio.to_thread`:
the `anthropic` SDK ships a natively async client (`AsyncAnthropic`).
"""

import asyncio
from collections.abc import AsyncIterator

import anthropic

from garagedeployer.domain.exceptions import LLMProviderError
from garagedeployer.infrastructure.llm.providers.base import LLMProvider


class AnthropicProvider(LLMProvider):
    """Completes prompts against the Anthropic Messages API, with retry on transient errors."""

    def __init__(
        self,
        api_key: str,
        model: str,
        client: anthropic.AsyncAnthropic | None = None,
        max_retries: int = 3,
        base_delay_seconds: float = 1.0,
    ) -> None:
        self._client = client or anthropic.AsyncAnthropic(api_key=api_key)
        self._model = model
        self._max_retries = max_retries
        self._base_delay = base_delay_seconds

    async def complete(self, system_prompt: str, user_prompt: str, *, max_tokens: int) -> str:
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                async with self._client.messages.stream(
                    model=self._model,
                    max_tokens=max_tokens,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_prompt}],
                ) as stream:
                    chunks: list[str] = []
                    async for text in stream.text_stream:
                        chunks.append(text)
                    return "".join(chunks)
            except anthropic.RateLimitError as exc:
                last_exc = exc
            except (anthropic.APIConnectionError, anthropic.APIStatusError) as exc:
                last_exc = exc
            if attempt < self._max_retries:
                await asyncio.sleep(self._base_delay * (2**attempt))
        raise LLMProviderError(
            f"Anthropic provider failed after {self._max_retries} retries"
        ) from last_exc

    async def stream(
        self, system_prompt: str, user_prompt: str, *, max_tokens: int
    ) -> AsyncIterator[str]:
        """Yield text deltas as the model produces them (Phase 5b live generation).

        Retry semantics differ from `complete()` on one point: retries only
        happen for failures that occur BEFORE any text was yielded. Once the
        consumer has received deltas, a transparent retry would replay text it
        already processed, so a mid-stream failure surfaces immediately as
        `LLMProviderError` (the adapter's provider-fallback chain decides what
        happens next).
        """
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            yielded = False
            try:
                async with self._client.messages.stream(
                    model=self._model,
                    max_tokens=max_tokens,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_prompt}],
                ) as stream:
                    async for text in stream.text_stream:
                        yielded = True
                        yield text
                    return
            except anthropic.RateLimitError as exc:
                last_exc = exc
            except (anthropic.APIConnectionError, anthropic.APIStatusError) as exc:
                last_exc = exc
            if yielded:
                raise LLMProviderError(
                    "Anthropic stream failed mid-response"
                ) from last_exc
            if attempt < self._max_retries:
                await asyncio.sleep(self._base_delay * (2**attempt))
        raise LLMProviderError(
            f"Anthropic provider failed after {self._max_retries} retries"
        ) from last_exc
