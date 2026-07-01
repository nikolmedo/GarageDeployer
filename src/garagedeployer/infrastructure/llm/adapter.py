"""CodeGeneratorAdapter: implements the CodeGenerator port via one or more LLM providers.

Design notes:

- **Provider fallback.** Providers are tried in the order given to the constructor;
  the first one to succeed wins. If every provider raises `LLMProviderError`, the
  adapter raises `LLMProviderError` itself, chaining the last provider's failure.
- **Security is non-negotiable.** `CodeValidator.validate_no_secrets` runs
  automatically after every successful generation/iteration; a Dockerfile-presence
  check (`validate_structure`) is intentionally NOT run automatically here — a
  missing Dockerfile is a recoverable condition a caller can fix via `iterate()`,
  not a hard security stop.
"""

from typing import Any
from uuid import UUID, uuid4

from garagedeployer.domain.exceptions import InvalidGenerationContextError, LLMProviderError
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.ports.code_generator import CodeGenerator
from garagedeployer.domain.services.code_validator import CodeValidator
from garagedeployer.infrastructure.llm import templates
from garagedeployer.infrastructure.llm.providers.base import LLMProvider


class CodeGeneratorAdapter(CodeGenerator):
    """Generates and iterates on project code by delegating to LLM providers."""

    def __init__(self, providers: list[LLMProvider], max_output_tokens: int = 8192) -> None:
        if not providers:
            raise ValueError("CodeGeneratorAdapter requires at least one LLMProvider")
        self._providers = providers
        self._max_output_tokens = max_output_tokens

    async def generate(self, prompt: str, context: dict[str, Any]) -> Generation:
        project_id = context.get("project_id")
        if not isinstance(project_id, UUID):
            raise InvalidGenerationContextError(
                "context['project_id'] is required and must be a UUID"
            )
        name = context.get("name") or f"generation-{uuid4().hex[:8]}"
        app_type = context.get("app_type", "web_app")
        services = context.get("services", [])

        system_prompt = templates.system_prompt_for(app_type, services)
        raw = await self._call_with_fallback(system_prompt, prompt)
        result_code = templates.parse_llm_response(raw)
        CodeValidator.validate_no_secrets(result_code)

        return Generation(
            project_id=project_id,
            name=name,
            status=GenerationStatus.COMPLETED,
            prompt=prompt,
            result_code=result_code,
        )

    async def iterate(self, feedback: str, current: Generation) -> Generation:
        current.record_feedback(feedback)
        system_prompt = templates.iteration_system_prompt(current.result_code, feedback)
        raw = await self._call_with_fallback(system_prompt, feedback)
        result_code = templates.parse_llm_response(raw)
        CodeValidator.validate_no_secrets(result_code)
        current.result_code = result_code
        current.status = GenerationStatus.COMPLETED
        return current

    async def _call_with_fallback(self, system_prompt: str, user_prompt: str) -> str:
        last_exc: Exception | None = None
        for provider in self._providers:
            try:
                return await provider.complete(
                    system_prompt, user_prompt, max_tokens=self._max_output_tokens
                )
            except LLMProviderError as exc:
                last_exc = exc
                continue
        raise LLMProviderError("All configured LLM providers failed") from last_exc
