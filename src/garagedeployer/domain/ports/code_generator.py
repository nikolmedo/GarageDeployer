"""Port for LLM-driven code generation."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from garagedeployer.domain.models.generation import Generation

# Progressive-preview callback: invoked with (path, content) each time a complete
# file becomes available DURING generation. Pure typing -- no infrastructure
# import; implementations decide whether they can stream (buffered backends may
# invoke it once per file only after the full response arrived, or never).
OnFileCallback = Callable[[str, str], None]


class CodeGenerator(ABC):
    """Boundary for generating and iterating on code via an LLM."""

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        context: dict[str, Any],
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        """Generate code from a natural language prompt and supporting context.

        `on_file`, when given, receives progressive per-file previews while the
        generation is still running. Previews are best-effort and advisory: the
        returned Generation's `result_code` is the only authoritative result.
        """
        ...

    @abstractmethod
    async def iterate(
        self,
        feedback: str,
        current: Generation,
        *,
        on_file: OnFileCallback | None = None,
    ) -> Generation:
        """Refine an existing generation based on user feedback.

        `on_file` has the same progressive-preview semantics as in `generate`.
        """
        ...
