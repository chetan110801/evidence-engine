"""From blocks to passages: what the search finds, and what the model reads.

A passage is about one thing. So it begins at a heading and ends at the end of a paragraph, if its
size allows that. Nothing overlaps and nothing is left out: all passages of a document, one after
the other, are its whole text. No sentence is cut in two, because the check looks for a quote in
one passage.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Literal

from evidence_engine.documents.reading.blocks import CELL, ROW, Block

# Bytes, because four of them are about a token in every script. In letters, a Hindi passage would
# be three times as long as an English one.
AIM = 1600  # about 400 tokens
LEAST = 400  # behind less than that, a heading begins no new passage
TABLE = 4800  # a larger table is cut between two rows
PARAGRAPH = "\n\n"  # between two blocks
LONGEST = 120  # letters of a heading, where it says which section something is from

# The end of a sentence, but not the full stop in "J. Smith", "Smith et al. (2010)" or "Art. 5".
_SENTENCE = re.compile(
    r"(?<!\b[A-Z])(?<!\bal)(?<!\bvs)(?<!\bNo)(?<!\bDr)(?<!\bArt)(?<!\bSec)(?<!\bFig)"
    r"[.!?…][\"'”’»)\]]*\s+(?=[^a-z])|[。？！।]\s*|\n"
)

type Mark = tuple[int, Literal["page", "heading", "table", "on"], int]


@dataclass(frozen=True)
class Passage:
    heading: str  # where it stands in its document: "3. Methods › 3.2 Patients"
    text: str  # its blocks, with an empty line between two of them
    page: int | None  # where it begins
    # At a place of the text: page 4 begins; a heading of level 2, a table; the paragraph has begun
    # in the passage before.
    marks: tuple[Mark, ...]


def where(
    heading: str, page: int | None, text: str, marks: Sequence[tuple[int, str, int]], letter: int
) -> tuple[str, int | None]:
    """The heading above this letter of a passage, and the page on which it stands. Short sections
    share a passage, and that is named after the first of them. A page can turn in it, too."""
    headings = [at for at, what, _ in marks if what == "heading"]
    first = 0  # where its first text begins. The headings above that have given it its name
    while first in headings and (end := text.find(PARAGRAPH, first)) >= 0:
        first = end + len(PARAGRAPH)
    above = [at for at in headings if first < at <= letter]
    if above:
        heading = text[above[-1] :].partition(PARAGRAPH)[0][:LONGEST]
    turned = [number for at, what, number in marks if what == "page" and at <= letter]
    return heading, turned[-1] if turned else page


@dataclass(frozen=True)
class _Part:
    text: str
    page: int | None
    marks: tuple[Mark, ...]


def cut(blocks: Iterable[Block]) -> Iterator[Passage]:
    path: list[tuple[int, str]] = []  # the headings above this place, with their levels
    now = _Building()
    for block in blocks:
        if block.kind == "heading":
            if now.may_end():
                yield now.done()
                now = _Building()
            path = [(level, text) for level, text in path if level < block.level]
            path.append((block.level, block.text))
            part = _Part(block.text, block.page, ((0, "heading", block.level),))
            now.add(part, _where(path), heading=True)
            continue
        named = path
        for part in _parts(block):
            if now.may_end() and now.size + _size(part.text) > AIM:
                yield now.done()
                now = _Building()
            now.add(part, _where(named))
            if block.kind == "table" and CELL not in (name := block.text.partition(ROW)[0]):
                named = [*path, (0, name)]  # the rest of it still knows which table it's from
    if now.parts:
        yield now.done()


@dataclass
class _Building:
    parts: list[_Part] = field(default_factory=list)
    size: int = 0
    heading: str = ""
    named: bool = False  # its first text has come
    waits: bool = False  # it ends with a heading, and that stays with what comes below it

    def may_end(self) -> bool:
        return self.size >= (AIM if self.waits else LEAST)

    def add(self, part: _Part, where: str, *, heading: bool = False) -> None:
        if not self.named:
            self.heading = where
        self.named = self.named or not heading
        self.waits = heading
        self.parts.append(part)
        self.size += _size(part.text)

    def done(self) -> Passage:
        text, page = "", self.parts[0].page
        marks: list[Mark] = []
        for part in self.parts:
            start = len(text) + (len(PARAGRAPH) if text else 0)
            if part.page != page and part.page is not None:
                marks.append((start, "page", part.page))
            marks += [(start + at, what, number) for at, what, number in part.marks]
            page = next((n for _, what, n in reversed(part.marks) if what == "page"), part.page)
            text += (PARAGRAPH if text else "") + part.text
        return Passage(self.heading, text, self.parts[0].page, tuple(marks))


def _size(text: str) -> int:
    return len(text.encode())


def _where(path: list[tuple[int, str]]) -> str:
    return " › ".join(text[:LONGEST] for _, text in path[-3:])


def _parts(block: Block) -> Iterator[_Part]:
    """The block, or what becomes of it if it's too large for one passage."""
    most = TABLE if block.kind == "table" else AIM
    if _size(block.text) <= most:
        ends = [len(block.text)]
    elif block.kind == "table":
        ends = _ends(block.text, [found.end() for found in re.finditer(ROW, block.text)], AIM)
    else:
        ends = _ends(block.text, [found.end() for found in _SENTENCE.finditer(block.text)], AIM)
    start = 0
    for end in ends:
        page = next((page for at, page in reversed(block.breaks) if at <= start), block.page)
        marks: list[Mark] = [(0, "on", 0)] if start else []
        if block.kind == "table":
            marks.append((0, "table", 0))
        marks += [(at - start, "page", page) for at, page in block.breaks if start < at < end]
        yield _Part(block.text[start:end].rstrip(), page, tuple(marks))
        start = end


def _ends(text: str, good: list[int], most: int) -> list[int]:
    """Where to cut: behind as many sentences or rows as fit. One that is too long for a passage
    is cut between two words, and a text without blanks somewhere."""
    ends: list[int] = []
    start = 0
    for one, two in zip([0, *good], [*good, len(text)], strict=True):
        if _size(text[start:two]) <= most:
            continue
        if one > start:
            ends.append(one)
            start = one
        while _size(text[start:two]) > most:
            piece = text[start:two].encode()[:most].decode(errors="ignore")
            blank = max(piece.rfind(" "), piece.rfind("\t"))
            start += blank + 1 if blank > len(piece) // 2 else len(piece)
            ends.append(start)
    return [*ends, len(text)]
