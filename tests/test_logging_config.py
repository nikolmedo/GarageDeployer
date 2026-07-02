"""Tests for the JSON logging formatter (Phase 8, Part C)."""

import json
import logging

from garagedeployer.logging_config import JSONFormatter


def _record(level: int = logging.INFO, msg: str = "hello %s", args=("world",)) -> logging.LogRecord:
    return logging.LogRecord(
        name="test.logger", level=level, pathname=__file__, lineno=1, msg=msg, args=args,
        exc_info=None,
    )


def test_format_produces_valid_json_with_expected_keys() -> None:
    formatted = JSONFormatter().format(_record())
    payload = json.loads(formatted)

    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.logger"
    assert payload["message"] == "hello world"
    assert "timestamp" in payload
    assert "exception" not in payload


def test_format_includes_exception_when_present() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record = logging.LogRecord(
            name="test.logger", level=logging.ERROR, pathname=__file__, lineno=1,
            msg="failed", args=(), exc_info=sys.exc_info(),
        )

    payload = json.loads(JSONFormatter().format(record))
    assert payload["level"] == "ERROR"
    assert "ValueError: boom" in payload["exception"]
