"""Incremental parsing of the LLM file-block wire format from streamed chunks.

Phase 5b: while a provider streams text deltas, this parser detects each file
block the moment its closing fence arrives, so files can be pushed to the
browser DURING generation instead of in a single burst at the end.

Grammar sharing: this module deliberately does NOT define its own fence syntax.
It matches `templates.FILE_BLOCK_RE` -- the exact regex `parse_llm_response`
uses -- against the growing buffer, emitting only newly-completed matches. A
block is therefore "complete" for streaming purposes if and only if the final
buffered parse would produce it, keeping progressive previews and the
authoritative result structurally identical.
"""

from garagedeployer.infrastructure.llm.templates import FILE_BLOCK_RE


class IncrementalFileParser:
    """Accumulates streamed text and yields (path, content) per completed block.

    Chunks may split fences, paths, or content at any byte boundary: matching
    always runs over the full accumulated buffer starting at the end of the
    last completed block, so partially-arrived fences simply do not match yet.
    Text between or after blocks (prose, trailing garbage) is ignored, exactly
    as `parse_llm_response` ignores it.
    """

    def __init__(self) -> None:
        self._buffer = ""
        self._scan_from = 0  # index just past the last completed block

    def feed(self, chunk: str) -> list[tuple[str, str]]:
        """Consume one text delta and return any file blocks it completed."""
        self._buffer += chunk
        completed: list[tuple[str, str]] = []
        for match in FILE_BLOCK_RE.finditer(self._buffer, self._scan_from):
            completed.append((match.group("path").strip(), match.group("content")))
            self._scan_from = match.end()
        return completed

    @property
    def text(self) -> str:
        """The full accumulated response text (for the final buffered parse)."""
        return self._buffer
