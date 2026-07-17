"""System prompt templates and response parsing for LLM code generation.

Plain functions returning strings — no on-disk template files. Kept in
`infrastructure/llm` (not `domain`) because it is tightly coupled to the wire
format the LLM adapters speak, not to a domain business rule.
"""

import re
from typing import Any

from garagedeployer.domain.exceptions import InvalidGeneratedCodeError

_RESPONSE_FORMAT_INSTRUCTIONS = (
    "Respond with one or more file blocks in this exact format, and nothing else:\n"
    "--- FILE: relative/path/to/file ---\n"
    "<full file content>\n"
    "--- END FILE ---\n"
)

_COMMON_REQUIREMENTS = (
    "Requirements:\n"
    "- Produce a minimal, runnable application.\n"
    "- You MUST include a `Dockerfile` at the project root.\n"
    "- Read the listen port from an environment variable (e.g. `PORT`).\n"
    "- Include basic error handling.\n"
    "- Configure the application via environment variables. Never hardcode secrets, "
    "API keys, passwords, or tokens.\n"
)

# Public: the ONE canonical fence grammar. `parse_llm_response` (buffered) and
# `streaming.IncrementalFileParser` (progressive) both match against this exact
# pattern, so a block is "complete" for streaming iff it would parse buffered.
FILE_BLOCK_RE = re.compile(
    r"--- FILE: (?P<path>[^\n]+?) ---\n(?P<content>.*?)\n--- END FILE ---",
    re.DOTALL,
)


def _web_app_prompt(services: list[dict[str, Any]]) -> str:
    return (
        "You are generating a minimal, runnable web application.\n"
        f"{_COMMON_REQUIREMENTS}"
        f"Supporting services available to this app: {services!r}\n"
    )


def _api_backend_prompt(services: list[dict[str, Any]]) -> str:
    return (
        "You are generating a minimal, runnable API backend service.\n"
        f"{_COMMON_REQUIREMENTS}"
        f"Supporting services available to this app: {services!r}\n"
    )


def _fullstack_prompt(services: list[dict[str, Any]]) -> str:
    return (
        "You are generating a minimal, runnable fullstack application "
        "(frontend + backend in the same project).\n"
        f"{_COMMON_REQUIREMENTS}"
        f"Supporting services available to this app: {services!r}\n"
    )


def _with_database_prompt(services: list[dict[str, Any]]) -> str:
    return (
        "You are generating a minimal, runnable application backed by a database.\n"
        f"{_COMMON_REQUIREMENTS}"
        "Read database connection details from environment variables; never hardcode them.\n"
        f"Supporting services available to this app: {services!r}\n"
    )


_APP_TYPE_PROMPTS = {
    "web_app": _web_app_prompt,
    "api_backend": _api_backend_prompt,
    "fullstack": _fullstack_prompt,
    "with_database": _with_database_prompt,
}


def system_prompt_for(app_type: str, services: list[dict[str, Any]]) -> str:
    """Build the system prompt for a fresh generation, dispatching on `app_type`."""
    builder = _APP_TYPE_PROMPTS.get(app_type, _web_app_prompt)
    return builder(services) + _RESPONSE_FORMAT_INSTRUCTIONS


def iteration_system_prompt(existing_files: dict[str, str], feedback: str) -> str:
    """Build the system prompt for refining an existing generation based on feedback."""
    files_section = "\n".join(
        f"--- FILE: {path} ---\n{content}\n--- END FILE ---"
        for path, content in existing_files.items()
    )
    return (
        "You previously generated the following project files:\n"
        f"{files_section}\n\n"
        "The user has provided this feedback:\n"
        f"{feedback}\n\n"
        "Produce the full updated set of project files (including unchanged files) "
        "reflecting this feedback.\n"
        f"{_RESPONSE_FORMAT_INSTRUCTIONS}"
    )


def parse_llm_response(raw: str) -> dict[str, str]:
    """Parse an LLM's delimiter-formatted response into a path -> content mapping."""
    matches = list(FILE_BLOCK_RE.finditer(raw))
    if not matches:
        raise InvalidGeneratedCodeError("LLM response contained no parseable FILE blocks")
    return {m.group("path").strip(): m.group("content") for m in matches}
