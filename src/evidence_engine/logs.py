"""Structured logs: one JSON object per line on stdout, each carrying the request's ID.

Google Cloud Logging reads JSON lines from a container's stdout and indexes their fields; it
recognises `severity` and `message` by name, so production logs are searchable by field with no
logging agent or library. Locally, LOG_FORMAT=console prints plain, readable lines instead.

Usage: call configure_logging() once at startup, then in each module
    log = logging.getLogger(__name__)
    log.info("loaded papers", extra={"papers": 200})   # values go in extra=, not in the text
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Literal, TextIO

# The ID of the request being handled. A ContextVar holds a separate value for each request,
# even when many requests run at once in one process (threads or asyncio tasks). The API sets
# it when a request arrives. It ends with the request, because each one is a task of its own.
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

# Attributes every LogRecord has. Anything else on a record came from extra={...} and becomes a
# field of its own in the JSON line.
_RECORD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """One JSON object per record: time, severity, logger, message, request_id, then extras."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if (rid := request_id.get()) is not None:
            entry["request_id"] = rid
        for key, value in vars(record).items():
            # The core fields above win: an extra named "severity" can't rewrite the level.
            if key not in _RECORD_ATTRIBUTES and key not in entry:
                entry[key] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        # default=str: a value JSON can't encode (a datetime, a UUID) is written as text, not lost.
        line = json.dumps(entry, default=str, ensure_ascii=False)
        # Half an emoji can't be written in UTF-8, and would cost the whole line. As \ud83d it can.
        return line.encode(errors="backslashreplace").decode()


class ConsoleFormatter(logging.Formatter):
    """A readable one-line format for local development, with the request ID when there is one."""

    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)-8s %(name)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        rid = request_id.get()
        return f"{line} [request {rid}]" if rid is not None else line


def configure_logging(
    level: str = "INFO",
    fmt: Literal["json", "console"] = "json",
    stream: TextIO | None = None,
) -> None:
    """Send every log record to stdout (or `stream`) in one format. Call once at startup."""
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else ConsoleFormatter())
    root = logging.getLogger()
    # Replace, don't add: calling this twice must not print every line twice.
    root.handlers[:] = [handler]
    root.setLevel(level)
    # Their INFO lines hold whole addresses, and the visitor's question is in there, or whole
    # errors. The record of a request is the only line that may hold a question, and it also says
    # when a call was repeated.
    for library in ("httpx2", "httpx", "langgraph"):
        logging.getLogger(library).setLevel(logging.WARNING)
