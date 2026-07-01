"""Unit tests for the LLM code generation infrastructure.

No test ever makes a real network call. `LLMProvider.complete` is faked directly
(via `_FakeProvider`, a minimal concrete `LLMProvider`) for adapter-level tests;
provider-level tests mock the underlying `anthropic`/`httpx` clients. All fixture
prompts, secrets, and code snippets are fabricated for testing purposes only.
"""

from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import anthropic
import httpx
import pytest

from garagedeployer.domain.exceptions import (
    InvalidGeneratedCodeError,
    InvalidGenerationContextError,
    LLMProviderError,
    SecretsDetectedError,
)
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.infrastructure.llm.adapter import CodeGeneratorAdapter
from garagedeployer.infrastructure.llm.providers.anthropic import AnthropicProvider
from garagedeployer.infrastructure.llm.providers.base import LLMProvider
from garagedeployer.infrastructure.llm.providers.openai_compat import OpenAICompatProvider
from garagedeployer.infrastructure.llm.templates import parse_llm_response

_VALID_RESPONSE = (
    "--- FILE: Dockerfile ---\n"
    "FROM python:3.12-slim\n"
    "--- END FILE ---\n"
    "--- FILE: main.py ---\n"
    "print('hello from a fabricated fixture app')\n"
    "--- END FILE ---\n"
)

_SECRET_RESPONSE = (
    "--- FILE: Dockerfile ---\n"
    "FROM python:3.12-slim\n"
    "--- END FILE ---\n"
    "--- FILE: config.py ---\n"
    'AWS_KEY = "AKIAABCDEFGHIJKLMNOP"\n'
    "--- END FILE ---\n"
)

_UNPARSEABLE_RESPONSE = "Sure, here is your app! (no file blocks at all)"


class _FakeProvider(LLMProvider):
    """Minimal concrete LLMProvider for adapter-level tests."""

    def __init__(
        self, responses: list[str] | None = None, exception: Exception | None = None
    ) -> None:
        self._responses = list(responses or [])
        self._exception = exception
        self.calls: list[tuple[str, str, int]] = []

    async def complete(self, system_prompt: str, user_prompt: str, *, max_tokens: int) -> str:
        self.calls.append((system_prompt, user_prompt, max_tokens))
        if self._exception is not None:
            raise self._exception
        return self._responses.pop(0)


class _FakeAnthropicStream:
    """Fakes the `async with client.messages.stream(...) as stream` context manager."""

    def __init__(self, chunks: list[str]) -> None:
        self._chunks = chunks

    async def __aenter__(self) -> "_FakeAnthropicStream":
        return self

    async def __aexit__(self, *exc_info: Any) -> bool:
        return False

    @property
    def text_stream(self) -> Any:
        async def _gen() -> Any:
            for chunk in self._chunks:
                yield chunk

        return _gen()


def _rate_limit_error() -> anthropic.RateLimitError:
    response = httpx.Response(429, request=httpx.Request("POST", "https://api.anthropic.com"))
    return anthropic.RateLimitError("rate limited", response=response, body=None)


# --- CodeGeneratorAdapter.generate ------------------------------------------------


async def test_generate_success_returns_completed_generation_with_parsed_files() -> None:
    provider = _FakeProvider(responses=[_VALID_RESPONSE])
    adapter = CodeGeneratorAdapter([provider])
    project_id = uuid4()
    context = {"project_id": project_id, "name": "demo-gen", "app_type": "web_app", "services": []}

    generation = await adapter.generate("build me a todo list app", context)

    assert generation.status == GenerationStatus.COMPLETED
    assert generation.project_id == project_id
    assert generation.name == "demo-gen"
    assert generation.result_code == {
        "Dockerfile": "FROM python:3.12-slim",
        "main.py": "print('hello from a fabricated fixture app')",
    }


async def test_generate_missing_project_id_raises_invalid_context_error() -> None:
    provider = _FakeProvider(responses=[_VALID_RESPONSE])
    adapter = CodeGeneratorAdapter([provider])

    with pytest.raises(InvalidGenerationContextError):
        await adapter.generate("build me a todo list app", {"name": "demo-gen"})


async def test_generate_unparseable_response_raises_invalid_generated_code_error() -> None:
    provider = _FakeProvider(responses=[_UNPARSEABLE_RESPONSE])
    adapter = CodeGeneratorAdapter([provider])
    context = {"project_id": uuid4()}

    with pytest.raises(InvalidGeneratedCodeError):
        await adapter.generate("build me a todo list app", context)


async def test_generate_with_hardcoded_secret_raises_secrets_detected_error() -> None:
    provider = _FakeProvider(responses=[_SECRET_RESPONSE])
    adapter = CodeGeneratorAdapter([provider])
    context = {"project_id": uuid4()}

    with pytest.raises(SecretsDetectedError):
        await adapter.generate("build me a todo list app", context)


async def test_generate_falls_back_to_second_provider_when_first_raises() -> None:
    failing_provider = _FakeProvider(exception=LLMProviderError("provider 1 is down"))
    working_provider = _FakeProvider(responses=[_VALID_RESPONSE])
    adapter = CodeGeneratorAdapter([failing_provider, working_provider])
    context = {"project_id": uuid4()}

    generation = await adapter.generate("build me a todo list app", context)

    assert generation.status == GenerationStatus.COMPLETED
    assert len(working_provider.calls) == 1


async def test_generate_raises_llm_provider_error_when_all_providers_fail() -> None:
    provider_a = _FakeProvider(exception=LLMProviderError("provider a is down"))
    provider_b = _FakeProvider(exception=LLMProviderError("provider b is down"))
    adapter = CodeGeneratorAdapter([provider_a, provider_b])
    context = {"project_id": uuid4()}

    with pytest.raises(LLMProviderError):
        await adapter.generate("build me a todo list app", context)


# --- CodeGeneratorAdapter.iterate --------------------------------------------------


async def test_iterate_appends_feedback_and_updates_result_code_preserving_id() -> None:
    iterated_response = (
        "--- FILE: Dockerfile ---\n"
        "FROM python:3.12-slim\n"
        "--- END FILE ---\n"
        "--- FILE: main.py ---\n"
        "print('now with a blue button')\n"
        "--- END FILE ---\n"
    )
    provider = _FakeProvider(responses=[iterated_response])
    adapter = CodeGeneratorAdapter([provider])
    current = Generation(
        project_id=uuid4(),
        name="demo-gen",
        prompt="build me a todo list app",
        result_code={"Dockerfile": "FROM python:3.12-slim\n", "main.py": "print('old')\n"},
    )
    original_id = current.id

    updated = await adapter.iterate("make the button blue", current)

    assert updated.id == original_id
    assert updated.feedback_history == ["make the button blue"]
    assert updated.status == GenerationStatus.COMPLETED
    assert updated.result_code["main.py"] == "print('now with a blue button')"


# --- AnthropicProvider --------------------------------------------------------------


async def test_anthropic_provider_retries_on_rate_limit_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "garagedeployer.infrastructure.llm.providers.anthropic.asyncio.sleep",
        AsyncMock(),
    )
    client = MagicMock()
    client.messages.stream = MagicMock(
        side_effect=[_rate_limit_error(), _FakeAnthropicStream(["Hello", " world"])]
    )
    provider = AnthropicProvider(
        api_key="fake-api-key",
        model="claude-opus-4-8",
        client=client,
        max_retries=3,
        base_delay_seconds=0.01,
    )

    result = await provider.complete("system prompt", "user prompt", max_tokens=100)

    assert result == "Hello world"
    assert client.messages.stream.call_count == 2


async def test_anthropic_provider_raises_llm_provider_error_after_exhausting_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "garagedeployer.infrastructure.llm.providers.anthropic.asyncio.sleep",
        AsyncMock(),
    )
    client = MagicMock()
    client.messages.stream = MagicMock(side_effect=_rate_limit_error())
    provider = AnthropicProvider(
        api_key="fake-api-key",
        model="claude-opus-4-8",
        client=client,
        max_retries=2,
        base_delay_seconds=0.01,
    )

    with pytest.raises(LLMProviderError) as exc_info:
        await provider.complete("system prompt", "user prompt", max_tokens=100)

    assert exc_info.value.__cause__ is not None
    assert client.messages.stream.call_count == 3


# --- OpenAICompatProvider ------------------------------------------------------------


async def test_openai_compat_provider_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "print('fabricated response body')"}}]},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://fake-llm.test")
    provider = OpenAICompatProvider(
        base_url="https://fake-llm.test", api_key="fake-key", model="fake-model", client=client
    )

    result = await provider.complete("system prompt", "user prompt", max_tokens=100)

    assert result == "print('fabricated response body')"


async def test_openai_compat_provider_retries_on_429_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "garagedeployer.infrastructure.llm.providers.openai_compat.asyncio.sleep",
        AsyncMock(),
    )
    call_count = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        call_count["n"] += 1
        if call_count["n"] == 1:
            return httpx.Response(429, json={"error": "rate limited"})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "print('second try worked')"}}]},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://fake-llm.test")
    provider = OpenAICompatProvider(
        base_url="https://fake-llm.test",
        api_key="fake-key",
        model="fake-model",
        client=client,
        max_retries=3,
        base_delay_seconds=0.01,
    )

    result = await provider.complete("system prompt", "user prompt", max_tokens=100)

    assert result == "print('second try worked')"
    assert call_count["n"] == 2


# --- templates.parse_llm_response ----------------------------------------------------


def test_parse_llm_response_multiple_files() -> None:
    result = parse_llm_response(_VALID_RESPONSE)

    assert result == {
        "Dockerfile": "FROM python:3.12-slim",
        "main.py": "print('hello from a fabricated fixture app')",
    }


def test_parse_llm_response_empty_raises() -> None:
    with pytest.raises(InvalidGeneratedCodeError):
        parse_llm_response(_UNPARSEABLE_RESPONSE)
