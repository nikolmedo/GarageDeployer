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
- **Streaming previews (Phase 5b).** When an `on_file` callback is passed, the
  adapter consumes `provider.stream()` through an `IncrementalFileParser`,
  invoking the callback the moment each file block completes. The streamed
  emissions are a progressive PREVIEW only: the authoritative result is still
  produced by running `templates.parse_llm_response` + `validate_no_secrets`
  over the full accumulated text, exactly as buffered mode does — same grammar,
  same validation, identical persisted result. Without a callback the adapter
  keeps the plain buffered `complete()` path.
- **Per-file secret guard on previews.** Streamed previews reach the browser
  before the final whole-result validation runs, so each file is scanned with
  `CodeValidator.scan_for_secrets` before being emitted; a suspicious file is
  withheld from the preview (the generation itself still fails at the final
  validation, as it always has). A failing callback is logged and never breaks
  the generation.
"""

import logging
from typing import Any
from uuid import UUID, uuid4

from garagedeployer.domain.exceptions import InvalidGenerationContextError, LLMProviderError
from garagedeployer.domain.models.generation import Generation, GenerationStatus
from garagedeployer.domain.ports.code_generator import CodeGenerator, OnFileCallback
from garagedeployer.domain.services.code_validator import CodeValidator
from garagedeployer.infrastructure.llm import templates
from garagedeployer.infrastructure.llm.providers.base import LLMProvider
from garagedeployer.infrastructure.llm.streaming import IncrementalFileParser

logger = logging.getLogger(__name__)


class CodeGeneratorAdapter(CodeGenerator):
    """Generates and iterates on project code by delegating to LLM providers."""

    def __init__(self, providers: list[LLMProvider], max_output_tokens: int = 8192) -> None:
        if not providers:
            raise ValueError("CodeGeneratorAdapter requires at least one LLMProvider")
        self._providers = providers
        self._max_output_tokens = max_output_tokens

    async def generate(
        self,
        prompt: str,
        context: dict[str, Any],
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        project_id = context.get("project_id")
        if not isinstance(project_id, UUID):
            raise InvalidGenerationContextError(
                "context['project_id'] is required and must be a UUID"
            )
        name = context.get("name") or f"generation-{uuid4().hex[:8]}"
        app_type = context.get("app_type", "web_app")
        services = context.get("services", [])

        system_prompt = templates.system_prompt_for(app_type, services)
        raw = await self._call_with_fallback(system_prompt, prompt, on_file=on_file)
        result_code = templates.parse_llm_response(raw)
        CodeValidator.validate_no_secrets(result_code)

        return Generation(
            project_id=project_id,
            name=name,
            status=GenerationStatus.COMPLETED,
            prompt=prompt,
            result_code=result_code,
        )

    async def iterate(
        self,
        feedback: str,
        current: Generation,
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        current.record_feedback(feedback)
        system_prompt = templates.iteration_system_prompt(current.result_code, feedback)
        raw = await self._call_with_fallback(system_prompt, feedback, on_file=on_file)
        result_code = templates.parse_llm_response(raw)
        CodeValidator.validate_no_secrets(result_code)
        current.result_code = result_code
        current.status = GenerationStatus.COMPLETED
        return current

    async def _call_with_fallback(
        self,
        system_prompt: str,
        user_prompt: str,
        on_file: OnFileCallback | None = None,
    ) -> str:
        last_exc: Exception | None = None
        for provider in self._providers:
            try:
                if on_file is not None:
                    return await self._stream_provider(
                        provider, system_prompt, user_prompt, on_file
                    )
                return await provider.complete(
                    system_prompt, user_prompt, max_tokens=self._max_output_tokens
                )
            except LLMProviderError as exc:
                last_exc = exc
                continue
        raise LLMProviderError("All configured LLM providers failed") from last_exc

    async def _stream_provider(
        self,
        provider: LLMProvider,
        system_prompt: str,
        user_prompt: str,
        on_file: OnFileCallback,
    ) -> str:
        """Consume a provider's stream, emitting per-file previews as blocks close.

        The parser is per-attempt: if this provider fails mid-stream and the
        fallback chain moves on, the next provider starts from a fresh buffer
        (re-emitting a file the browser already saw is harmless -- the editor
        overwrites by path).
        """
        parser = IncrementalFileParser()
        async for chunk in provider.stream(
            system_prompt, user_prompt, max_tokens=self._max_output_tokens
        ):
            for path, content in parser.feed(chunk):
                self._emit_preview(on_file, path, content)
        return parser.text

    @staticmethod
    def _emit_preview(on_file: OnFileCallback, path: str, content: str) -> None:
        if CodeValidator.scan_for_secrets({path: content}):
            # Withhold suspicious files from the live preview; the final
            # whole-result validate_no_secrets still fails the generation.
            logger.warning("Withholding streamed preview of %r: possible hardcoded secret", path)
            return
        try:
            on_file(path, content)
        except Exception:  # noqa: BLE001 - a preview callback must never kill generation
            logger.exception("on_file preview callback failed for %r", path)
