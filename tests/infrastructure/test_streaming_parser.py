"""Unit tests for IncrementalFileParser (Phase 5b streamed fence parsing).

Every expectation is cross-checked against `templates.parse_llm_response`: the
parser shares its regex, so any complete input MUST yield the same file set no
matter how it is chunked.
"""

from garagedeployer.infrastructure.llm.streaming import IncrementalFileParser
from garagedeployer.infrastructure.llm.templates import parse_llm_response

_TWO_FILES = (
    "--- FILE: Dockerfile ---\n"
    "FROM python:3.12-slim\n"
    "--- END FILE ---\n"
    "--- FILE: src/main.py ---\n"
    "print('hello')\n"
    "print('world')\n"
    "--- END FILE ---\n"
)


def _feed_all(parser: IncrementalFileParser, chunks: list[str]) -> list[tuple[str, str]]:
    emitted: list[tuple[str, str]] = []
    for chunk in chunks:
        emitted.extend(parser.feed(chunk))
    return emitted


def test_single_chunk_emits_all_files_matching_buffered_parse() -> None:
    parser = IncrementalFileParser()

    emitted = parser.feed(_TWO_FILES)

    assert dict(emitted) == parse_llm_response(_TWO_FILES)
    assert [path for path, _ in emitted] == ["Dockerfile", "src/main.py"]
    assert parser.text == _TWO_FILES


def test_file_emitted_the_moment_its_closing_fence_arrives() -> None:
    parser = IncrementalFileParser()

    assert parser.feed("--- FILE: a.py ---\ncontent\n") == []  # no closing fence yet
    first = parser.feed("--- END FILE ---\n--- FILE: b.py ---\nmore")
    assert first == [("a.py", "content")]
    second = parser.feed("\n--- END FILE ---")
    assert second == [("b.py", "more")]


def test_chunks_split_mid_fence_and_mid_path() -> None:
    parser = IncrementalFileParser()
    # Split inside the opening fence, inside the path, inside the closing fence.
    chunks = ["--- FI", "LE: src/ma", "in.py ---\npri", "nt('x')\n--- END", " FILE ---\n"]

    emitted = _feed_all(parser, chunks)

    assert emitted == [("src/main.py", "print('x')")]
    assert dict(emitted) == parse_llm_response(parser.text)


def test_character_by_character_streaming_matches_buffered_parse() -> None:
    parser = IncrementalFileParser()

    emitted = _feed_all(parser, list(_TWO_FILES))

    assert dict(emitted) == parse_llm_response(_TWO_FILES)


def test_each_completed_file_is_emitted_exactly_once() -> None:
    parser = IncrementalFileParser()
    parser.feed("--- FILE: a.py ---\nx\n--- END FILE ---\n")

    # Later chunks must not re-emit the already-completed block.
    assert parser.feed("some interstitial prose\n") == []
    assert parser.feed("--- FILE: b.py ---\ny\n--- END FILE ---\n") == [("b.py", "y")]


def test_prose_and_trailing_garbage_are_ignored() -> None:
    parser = IncrementalFileParser()
    chunks = [
        "Sure! Here is your app:\n",
        "--- FILE: main.py ---\nprint('hi')\n--- END FILE ---\n",
        "That's all. Let me know if you need anything else!",
    ]

    emitted = _feed_all(parser, chunks)

    assert emitted == [("main.py", "print('hi')")]


def test_response_with_no_file_blocks_emits_nothing() -> None:
    parser = IncrementalFileParser()

    emitted = _feed_all(parser, ["Sorry, I cannot ", "produce files today."])

    assert emitted == []


def test_multiline_content_and_fence_lookalikes_inside_content() -> None:
    raw = (
        "--- FILE: notes.md ---\n"
        "This mentions --- FILE: fake --- inline (no newline structure)\n"
        "--- END FILE ---\n"
    )
    parser = IncrementalFileParser()

    emitted = _feed_all(parser, [raw[:20], raw[20:]])

    assert dict(emitted) == parse_llm_response(raw)


def test_incremental_result_equals_buffered_for_arbitrary_chunkings() -> None:
    for size in (1, 3, 7, 16, 64, len(_TWO_FILES)):
        parser = IncrementalFileParser()
        chunks = [_TWO_FILES[i : i + size] for i in range(0, len(_TWO_FILES), size)]

        emitted = _feed_all(parser, chunks)

        assert dict(emitted) == parse_llm_response(_TWO_FILES), f"chunk size {size}"
