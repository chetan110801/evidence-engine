"""From lines to headings, paragraphs and tables.

All that's known of a line is where it stands, in which font and how large. The rest is worked out:

1. What repeats at the edges of the pages is kept once. Otherwise the title of a page and its
   number would stand in the middle of a sentence.
2. Lines become pieces: what stands closely below each other and looks the same.
3. What is a piece? A look (a size and a font) that mostly stands in long pieces is one of the
   text. A short piece in another look is a heading, if it stands right above a text. So are
   words in another font with which a paragraph begins: "Materials. All chemicals were".
4. Pieces become blocks. A paragraph goes on in the next column, on the next page and behind a
   figure. A table stays together, with the line that names it.

Nothing in here knows about PDFs. A program that reads scans could give us its lines, too.
"""

import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from statistics import median

from evidence_engine.documents.reading.blocks import CELL, ROW, Block

EDGE = 0.14  # of a page's height: where its title and its number stand
LARGE = 1.15  # times the text. In 131 files, no title that counts the pages was larger than 1.11
LONG = 250  # signs. A piece with more of them is a paragraph

_NAMED = r"\s*[A-Z]?\d+[a-z]?(?:\s*[.:|–—-]|\s+[^a-z\s]|\s*$)"  # "2. Side effects", not "2 shows"
_TABLE = re.compile(r"(?i:table|tab\.|tabelle|tableau|tabla|cuadro)" + _NAMED)
_FIGURE = re.compile(r"(?i:figure|fig\.?|box|scheme|chart|abbildung|abb\.|figura|schéma)" + _NAMED)
ITEM = re.compile(  # "•", "2.", "2.1", "(b)", "iv)"
    r"(?:[•●○◦▪■–—*·‣⁃-]|\(?(?:\d{1,3}(?:\.\d{1,3})*|[a-zA-Z]|[ivxIVX]{1,5})[.)]|\d+(?:\.\d+)+)\s"
)
_NUMBER = re.compile(r"(\d{1,2}(?:\.\d{1,2}){0,4})\.?\s")
_DEEP = re.compile(r"\d{1,2}(?:\.\d{1,2})+\.?\s+\w")  # "2.4.1. Patients"
_OVER = re.compile(r"[.!?:;…。？！।](?:[\"'”’»)\]\s]|\[?\d[\d,–-]*\]?)*$")  # a sentence has ended
_BREAKS_OFF = re.compile(r"[^\W\d_],?\)*$")  # with a word, and no sign behind it
_HYPHEN = re.compile(r"\w[-‐]$")
_SOURCE = re.compile(r"\b(?:19|20)\d\d[a-z]?\W*$")  # "Baker RJ. 1978.", in a list of sources

type Look = tuple[float, str]  # size and font


@dataclass
class Line:
    page: int
    text: str
    left: float
    right: float
    base: float  # the height at which its letters stand
    size: float
    font: str
    height: float = 0.5  # of its page: 0 is the bottom, 1 the top
    split: bool = False  # its last word goes on in the next line, without a hyphen of its own
    turned: bool = False  # it lies on its side

    @property
    def look(self) -> Look:
        return self.size, self.font

    @property
    def width(self) -> float:
        return self.right - self.left


type Piece = list[Line]


def blocks(lines: Sequence[Line]) -> Iterator[Block]:
    lines = _once([line for line in lines if line.text])
    if lines:
        pieces = _pieces(lines)
        text = _looks_of_text(pieces)
        yield from _Writer(lines, text).written(pieces, _kinds(pieces, text))


def _main(lines: Sequence[Line]) -> Look:
    """The look of most letters."""
    looks = Counter[Look]()
    for line in lines:
        looks[line.look] += len(line.text)
    return looks.most_common(1)[0][0]


# ---------------------------------------------------------------- 1. what repeats is kept once
def _once(lines: list[Line]) -> list[Line]:
    """The first one stays: "Version 3 of May" may stand nowhere else."""
    often = max(2, min(3, len({line.page for line in lines})))
    size, _ = _main(lines) if lines else (0, "")
    same: dict[str, list[Line]] = {}
    for line in lines:
        if not EDGE < line.height < 1 - EDGE:
            words = re.sub(r"\d+|\b[ivxlc]+\b", "#", line.text.lower())
            same.setdefault(" ".join(words.split()), []).append(line)
    again = {
        id(line)
        for group in same.values()
        if len({line.page for line in group}) >= often and _runs_along(group, size)
        for line in group[1:]
    }
    return [line for line in lines if id(line) not in again]


def _runs_along(group: list[Line], size: float) -> bool:
    """Each number in it stays the same, or counts the pages. In a table's row it does neither.

    Words in large letters count something else: "Question 5", on top of page 5."""
    large = all(line.size > LARGE * size and re.search(r"[^\W\d_]{3}", line.text) for line in group)
    rows = [[int(number[-9:]) for number in re.findall(r"\d+", line.text)] for line in group]
    for column in zip(*rows, strict=False):
        steps = [number - line.page for number, line in zip(column, group, strict=True)]
        ways = [column] if large else [column, steps]
        if max(Counter(way).most_common(1)[0][1] for way in ways) < 0.6 * len(group):
            return False
    return True


# ---------------------------------------------------------------- 2. lines become pieces
def _pieces(lines: list[Line]) -> list[Piece]:
    main = _main(lines)
    width = median(line.width for line in lines if line.look == main)
    steps: dict[float, Counter[float]] = {}  # from one line to the next, for each size
    for one, two in pairwise(lines):
        if one.page == two.page and one.size == two.size and one.base > two.base:
            step = round((one.base - two.base) / one.size, 1)
            steps.setdefault(one.size, Counter())[step] += 1
    normal = {size: min(many.most_common(1)[0][0], 2.5) for size, many in steps.items()}
    pieces: list[Piece] = []
    for line in lines:
        if pieces and _goes_on(pieces[-1], line, normal.get(line.size, 1.2), main, width):
            pieces[-1].append(line)
        else:
            pieces.append([line])
    return pieces


def _goes_on(piece: Piece, line: Line, normal: float, main: Look, width: float) -> bool:
    first, last = piece[0], piece[-1]
    if (last.page, last.turned) != (line.page, line.turned):
        return False
    if _begins(piece, line, main):
        return False
    if abs(last.size - line.size) > 0.05 * last.size:
        return False
    step = (last.base - line.base) / last.size
    if abs(step) <= 0.3:  # the same line, a bit further to the right
        return True
    if not 0 < step < normal + 0.35:
        return False
    over = _OVER.search(last.text) is not None
    early = last.right < max(one.right for one in [*piece, line]) - 2 * last.size
    if last.font != line.font:
        # A heading ends somewhere in its line. Bold words at the start of a paragraph don't.
        heading = early and all(one.font == last.font for one in piece)
        if over or heading or step > normal + 0.1:
            return False
    if last.text.isupper() and not line.text.isupper() and (early or last.look != main):
        return False
    if last.width < 0.8 * width and last.font != line.font and main not in (last.look, line.look):
        return False  # one heading below another
    if early and (over or _DEEP.match(first.text)):
        return False
    begun = ITEM.match(first.text) or _NUMBER.match(first.text)
    return not (ITEM.match(line.text) and (over or begun))


def _begins(piece: Piece, line: Line, main: Look) -> bool:
    """ "Statistical analysis. The groups were ...": is the piece a heading, and does a paragraph
    begin behind it, in the same line?"""
    last, words = piece[-1], " ".join(one.text for one in piece)
    return (
        last.font != main[1] == line.font
        and last.page == line.page
        and abs(last.base - line.base) <= 0.3 * line.size
        and line.text[0].isalpha()  # not "Science. 2016, 354": a magazine among the sources
        and len(piece) <= 4
        and len(words) <= 200
        and words[0].isalnum()
        and words.endswith((".", "?", "!"))
        and sum(sign.isalpha() for sign in words) >= 3
        and all(one.font == last.font for one in piece)
        and not (_TABLE.match(words) or _FIGURE.match(words) or _SOURCE.search(words))
    )


# ---------------------------------------------------------------- 3. what is a piece?
def _looks_of_text(pieces: list[Piece]) -> dict[Look, float]:
    """The looks that mostly stand in long pieces, and how wide their lines are."""
    long, short, widths = Counter[Look](), Counter[Look](), dict[Look, list[float]]()
    for piece in pieces:
        many = sum(len(line.text) for line in piece)
        for line in piece:
            (long if many > LONG else short)[line.look] += len(line.text)
            if many > LONG:
                widths.setdefault(line.look, []).append(line.width)
    text = {look: median(widths[look]) for look, many in long.items() if many > short[look]}
    main = _main([line for piece in pieces for line in piece])
    return {main: 0.0} | text


def _kinds(pieces: list[Piece], text: dict[Look, float]) -> list[str]:
    """A heading stands right above a text, or above a smaller heading that does. A look that
    mostly doesn't is one of labels, such as those in a figure or in the head of a table. Then
    only those that do are headings, if there are a few."""
    kinds = [_kind(piece, text) for piece in pieces]
    main = next(iter(text))
    for at, (piece, other) in enumerate(pairwise(pieces)):
        if kinds[at + 1] == "text" and _begins(piece, other[0], main):
            kinds[at] = "title"
    leads: dict[Look, dict[int, bool]] = {}
    good = False  # does the piece below lead to a text?
    for at in reversed(range(len(pieces))):
        if kinds[at] == "heading":
            if at + 1 == len(pieces) or not _above(pieces[at], pieces[at + 1]):
                good = False
            elif kinds[at + 1] != "heading":
                good = kinds[at + 1] == "title" or _main(pieces[at + 1]) in text
            leads.setdefault(pieces[at][0].look, {})[at] = good
    for seen in leads.values():
        many = sum(seen.values())
        for at, good in seen.items():
            if many * 2 <= len(seen) and not (good and many >= 3):
                kinds[at] = "aside"
    return kinds


def _kind(piece: Piece, text: dict[Look, float]) -> str:
    """Heading, text, table, or something at the side: a label, a footnote, the name of a figure."""
    words = " ".join(line.text for line in piece)
    letters = sum(sign.isalpha() for sign in words)
    if _TABLE.match(words) or _FIGURE.match(words):
        return "aside"
    if sum(CELL in line.text for line in piece) * 2 >= len(piece):
        return "table"
    if len(piece) <= 4 and letters >= 3 and len(words) <= 200:
        other = _main(piece) not in text or words.isupper() or _DEEP.match(words)
        if other and not words.endswith((".", ",", ";", ":")):
            return "heading"
    if letters < 0.5 * len(words.replace(" ", "")):
        return "aside"
    return "text" if _main(piece) in text else "aside"


def _above(piece: Piece, other: Piece) -> bool:
    last, first = piece[-1], other[0]
    left, right = min(line.left for line in other), max(line.right for line in other)
    return (
        last.page == first.page
        and 0 < last.base - first.base < 4 * max(last.size, first.size)
        and last.size >= 0.7 * first.size
        and left < last.right
        and last.left < right
        and (
            last.left <= first.left + last.size  # at the edge, or in the middle
            or abs(left + right - last.left - last.right) < 4 * last.size
        )
    )


def _rank(piece: Piece) -> tuple[float, str]:
    """What stands higher comes first: large letters before small ones. Capitals count as larger."""
    capitals = "".join(line.text for line in piece).isupper()
    return -piece[0].size * (1.15 if capitals else 1), piece[0].font


# ---------------------------------------------------------------- 4. pieces become blocks
@dataclass
class _Open:
    """A paragraph that may go on somewhere else."""

    at: int  # its place among the blocks
    full: bool  # its last line reaches the edge
    long: bool  # it's a whole paragraph, and breaks off in the middle of a sentence
    split: bool  # in the middle of a word


@dataclass
class _Writer:
    lines: list[Line]
    text: dict[Look, float]
    done: list[Block] = field(default_factory=list)

    def written(self, pieces: list[Piece], kinds: list[str]) -> list[Block]:
        self.known = _known(self.lines)
        ranks = {_rank(p) for p, kind in zip(pieces, kinds, strict=True) if kind == "heading"}
        levels = {rank: level for level, rank in enumerate(sorted(ranks), 1)}
        still_open: dict[float, _Open] = {}  # one for each size of letters
        for kind, group in _groups(pieces, kinds, _main(self.lines)):
            first = group[0]
            page, words = first[0].page, ROW.join(self._words(piece) for piece in group)
            if kind in ("heading", "title"):
                number = _NUMBER.match(words)
                level = len(levels) + 1 if kind == "title" else levels[_rank(first)]
                level = number[1].count(".") + 1 if number else level
                self.done.append(Block("heading", " ".join(words.split()), page, level))
                still_open.clear()
            elif kind == "text":
                look = _main(first)
                before = still_open.pop(look[0], None)
                if before and self._continues(before, page, words):
                    at = before.at
                    self.done[at] = self._joined(before, page, words)
                else:
                    at = len(self.done)
                    self.done.append(Block("text", words, page))
                last = first[-1]
                if last.split or not _OVER.search(last.text):
                    full = last.split or last.width > 0.8 * self.text.get(look, 0)
                    long = len(words) > LONG and _BREAKS_OFF.search(words) is not None
                    still_open[look[0]] = _Open(at, full, long, last.split)
            else:
                self.done.append(Block("table" if kind == "table" else "text", words, page))
        return self.done

    def _continues(self, before: _Open, page: int, words: str) -> bool:
        # A page may end anywhere, so even a short last line can be in the middle of a sentence.
        cut = before.long and not ITEM.match(words)
        near = page <= _last_page(self.done[before.at]) + 2
        return near and (before.full or words[:1].islower() or cut)

    def _joined(self, before: _Open, page: int, words: str) -> Block:
        block = self.done[before.at]
        text = self._glued(block.text, words, split=before.split)
        new = ((len(text) - len(words), page),) if page != _last_page(block) else ()
        return Block("text", text, block.page, breaks=block.breaks + new)

    def _words(self, piece: Piece) -> str:
        words = piece[0].text
        right = max(line.right for line in piece)
        for before, line in pairwise(piece):
            if abs(before.base - line.base) <= 0.3 * line.size:  # still the same line
                gap = (line.left - before.right) / line.size
                words += (CELL if gap > 1.2 else " " if gap > 0.15 else "") + line.text
            elif before.split:
                words = self._glued(words, line.text, split=True)
            elif CELL in line.text + before.text or before.right < right - 0.3 * (
                right - before.left
            ):
                words += ROW + line.text  # a row, or a line that stops early, as in an address
            else:
                words = self._glued(words, line.text, split=False)
        return words

    def _glued(self, words: str, more: str, *, split: bool) -> str:
        """Two lines as one text. A word that was split at the end of a line becomes whole again."""
        if not split and not _HYPHEN.search(words):
            return f"{words} {more}"
        words = words.rstrip("-‐")
        end = re.sub(r"^\W+", "", words[-60:].lower().rpartition(" ")[2])
        found = re.match(r"\w*", more.lower())
        start = found[0] if found else ""
        known = self.known
        if known[f"{end}-{start}"] or (not known[end + start] and known[end] and known[start]):
            return f"{words}-{more}"  # "long-term" has a hyphen of its own
        return words + more


def _groups(pieces: list[Piece], kinds: list[str], main: Look) -> Iterator[tuple[str, list[Piece]]]:
    """The pieces of one table belong together, and so do the labels of one figure."""
    group: list[Piece] = []
    now = ""
    for piece, kind in zip(pieces, kinds, strict=True):
        names_a_table = _TABLE.match(piece[0].text) is not None
        if group and piece[0].page == group[0][0].page and not names_a_table:
            if kind == "text":  # some cells are as long as a paragraph
                fits = _main(piece) != main and piece[0].size <= 1.05 * group[-1][0].size
            else:
                fits = kind not in ("heading", "title")
            if (now == "table" and fits) or now == kind == "aside":
                group.append(piece)
                continue
        if group:
            yield now, group
        now, group = "table" if names_a_table else kind, [piece]
    if group:
        yield now, group


def _known(lines: list[Line]) -> Counter[str]:
    """The words of the document, without the halves of those that were split."""
    known = Counter[str]()
    half = False
    for line in lines:
        words = re.findall(r"\w+(?:-\w+)*", line.text.lower().replace("‐", "-"))
        cut = line.split or _HYPHEN.search(line.text) is not None
        known.update(words[half : len(words) - cut])
        half = cut
    return known


def _last_page(block: Block) -> int:
    return block.breaks[-1][1] if block.breaks else block.page or 0
