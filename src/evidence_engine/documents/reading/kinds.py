"""Which kind of file is it? Its own first bytes say so. Its name could say anything."""

import codecs
import re
from typing import Literal

type Kind = Literal["pdf", "word", "text"]

_WEB = re.compile(rb"\s*(?:<\?xml[^>]*>\s*)?<(?:!doctype html|html)", re.IGNORECASE)
_SIGNALS = re.compile(rb"[\x00-\x08\x0e-\x1a\x1c-\x1f\x7f]")  # no text has them


def kind_of(file: bytes) -> Kind | None:
    """None: one that we can't read."""
    start = file[:1024]
    if b"%PDF-" in start:
        return "pdf"
    if start.startswith(b"PK\x03\x04"):  # a zip. Tables and slides are zips as well
        return "word" if b"word/document.xml" in file else None
    if start.startswith((b"{\\rtf", b"\xd0\xcf\x11\xe0")) or _WEB.match(start):
        return None  # rich text, an old Word file (or a locked one), and a web page
    if start.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "text"
    return None if _SIGNALS.search(file) else "text"
