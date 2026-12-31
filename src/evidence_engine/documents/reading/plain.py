"""A plain text or a Markdown file, turned into headings and paragraphs."""

import codecs
import re
from collections.abc import Iterator

from evidence_engine.documents.reading.blocks import ROW, Block, CantReadError, clean

_MARKDOWN = re.compile(r"(#{1,6})\s+(\S.*?)\s*#*")
_CHAPTER = re.compile(
    r"(?:chapter|book|part|section|article|act|kapitel|teil|artikel|chapitre|livre|cap[ií]tulo|libro)"
    r"\s+(?:\d+|[ivxlcdm]+)\b[^\n]{0,80}",
    re.IGNORECASE,
)
_HAS_BREAKS = re.compile(r"[-*+•|>]\s|\d+[.)]\s|\s{4}|```|\|")  # lists, tables, code


def read(file: bytes) -> list[Block]:
    return list(_blocks(clean(_decoded(file).replace("\r\n", "\n").replace("\r", "\n"))))


def _decoded(file: bytes) -> str:
    if file.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252", "latin-1"]
    for encoding in encodings:
        try:
            return file.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise CantReadError("damaged")


def _blocks(text: str) -> Iterator[Block]:
    for part in re.split(r"\n[ \t]*\n", text):
        lines = [line.rstrip() for line in part.split("\n") if line.strip()]
        # In Markdown, a heading may stand right on top of its text.
        while lines and (found := _MARKDOWN.fullmatch(lines[0].strip())):
            yield Block("heading", found[2], level=len(found[1]))
            lines = lines[1:]
        if not lines:
            continue
        only = lines[0].strip()
        if len(lines) == 1 and len(only) <= 100 and _is_title(only):
            yield Block("heading", only, level=1 if only.isupper() else 2)
        elif any(_HAS_BREAKS.match(line) for line in lines) or not _wrapped(lines):
            yield Block("text", ROW.join(line.strip() for line in lines))
        else:
            yield Block("text", " ".join(line.strip() for line in lines))


def _is_title(line: str) -> bool:
    capitals = line.isupper() and sum(sign.isalpha() for sign in line) >= 3
    return capitals or _CHAPTER.fullmatch(line) is not None


def _wrapped(lines: list[str]) -> bool:
    """Lines that only end because the page was full. A poem and an address have shorter ones."""
    return all(len(line) >= 45 for line in lines[:-1])
