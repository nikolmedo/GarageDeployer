"""OpenAI-compatible LLM provider.

Talks directly to the OpenAI Chat Completions REST wire format via `httpx`, rather
than depending on the `openai` SDK package. "OpenAI-compatible" describes the wire
format (used by many self-hosted and third-party inference servers), not a
dependency on OpenAI's own SDK.

Streaming (Phase 5b): this provider deliberately does NOT override
`LLMProvider.stream` -- it inherits the base implementation, which buffers via
`complete()` and yields the full response as one chunk. Live per-file preview
therefore degrades gracefully to a single end-of-run burst on this backend;
implementing SSE (`stream: true`) parsing is a possible later enhancement.
"""

import asyncio

import httpx

from garagedeployer.domain.exceptions import LLMProviderError
from garagedeployer.infrastructure.llm.providers.base import LLMProvider


class OpenAICompatProvider(LLMProvider):
    """Completes prompts against an OpenAI-compatible `/chat/completions` endpoint."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        model: str,
        client: httpx.AsyncClient | None = None,
        max_retries: int = 3,
        base_delay_seconds: float = 1.0,
    ) -> None:
        self._client = client or httpx.AsyncClient(base_url=base_url, timeout=60.0)
        self._api_key = api_key
        self._model = model
        self._max_retries = max_retries
        self._base_delay = base_delay_seconds

    async def complete(self, system_prompt: str, user_prompt: str, *, max_tokens: int) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": max_tokens,
            "stream": False,
        }
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.post(
                    "/chat/completions", json=payload, headers=headers
                )
                response.raise_for_status()
                return str(response.json()["choices"][0]["message"]["content"])
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code != 429:
                    raise LLMProviderError(f"OpenAI-compatible provider error: {exc}") from exc
            except httpx.TransportError as exc:
                last_exc = exc
            if attempt < self._max_retries:
                await asyncio.sleep(self._base_delay * (2**attempt))
        raise LLMProviderError("OpenAI-compatible provider failed after retries") from last_exc
