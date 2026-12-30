"""Logging: JSON lines with the core fields, the request ID, extras and exceptions."""

import io
import json
import logging
from collections.abc import Iterator

import pytest

from evidence_engine.logs import ConsoleFormatter, JsonFormatter, configure_logging, request_id


@pytest.fixture(autouse=True)
def _restore_root_logger() -> Iterator[None]:
    """configure_logging changes the root logger; undo it so other tests aren't affected."""
    root = logging.getLogger()
    level = root.level
    yield
    for handler in root.handlers[:]:
        if isinstance(handler.formatter, JsonFormatter | ConsoleFormatter):
            root.removeHandler(handler)
    root.setLevel(level)


def _json_lines(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_a_line_has_the_core_fields_and_the_extras() -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", stream=out)
    logging.getLogger("evidence_engine.ingest").info("loaded papers", extra={"papers": 3})
    (line,) = _json_lines(out)
    assert line["severity"] == "INFO"
    assert line["message"] == "loaded papers"
    assert line["logger"] == "evidence_engine.ingest"
    assert line["papers"] == 3
    assert str(line["time"]).endswith("+00:00")


def test_the_request_id_is_on_every_line_while_it_is_set() -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", stream=out)
    log = logging.getLogger("t")
    token = request_id.set("req-123")
    try:
        log.info("inside the request")
    finally:
        request_id.reset(token)
    log.info("after the request")
    inside, after = _json_lines(out)
    assert inside["request_id"] == "req-123"
    assert "request_id" not in after


def test_an_exception_is_logged_with_its_traceback() -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", stream=out)
    try:
        raise ValueError("bad page")
    except ValueError:
        logging.getLogger("t").exception("ingestion failed")
    (line,) = _json_lines(out)
    assert line["severity"] == "ERROR"
    assert "ValueError: bad page" in str(line["exception"])


def test_half_an_emoji_doesnt_cost_the_line() -> None:
    out = io.TextIOWrapper(
        io.BytesIO(), encoding="utf-8", write_through=True
    )  # as strict as stdout
    configure_logging("INFO", "json", stream=out)
    logging.getLogger("t").info("a paper", extra={"title": "half \ud83d"})
    out.seek(0)
    assert json.loads(out.read())["title"] == "half \ud83d"


def test_extras_cannot_overwrite_the_core_fields() -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", stream=out)
    logging.getLogger("t").warning("careful", extra={"severity": "DEBUG", "time": "never"})
    (line,) = _json_lines(out)
    assert line["severity"] == "WARNING"
    assert line["time"] != "never"


def test_configuring_twice_does_not_duplicate_lines() -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", stream=out)
    configure_logging("INFO", "json", stream=out)
    logging.getLogger("t").info("once")
    assert len(_json_lines(out)) == 1


def test_records_below_the_level_are_dropped() -> None:
    out = io.StringIO()
    configure_logging("WARNING", "json", stream=out)
    logging.getLogger("t").info("not shown")
    assert out.getvalue() == ""


@pytest.mark.parametrize("library", ["httpx2", "httpx", "langgraph.pregel._retry"])
def test_the_question_never_stands_in_a_line_of_a_library(library: str) -> None:
    out = io.StringIO()
    configure_logging("INFO", "json", stream=out)
    logging.getLogger(library).info("HTTP Request: GET https://search.example/?q=my+question")
    assert out.getvalue() == ""


def test_the_console_format_is_plain_text_with_the_request_id() -> None:
    out = io.StringIO()
    configure_logging("INFO", "console", stream=out)
    token = request_id.set("req-9")
    try:
        logging.getLogger("t").info("hello")
    finally:
        request_id.reset(token)
    text = out.getvalue()
    assert "hello" in text
    assert "req-9" in text
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)
