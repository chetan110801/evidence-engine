"""From a PDF to lines. A PDF only says which letter stands where, and in which font.

The letters come in the order in which the file draws them. That's nearly always the order of
reading, with two columns, too (measured: section 15 of the design). layout.py makes paragraphs of
the lines.
"""

import ctypes
import math
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby
from statistics import median

import pypdfium2
from pypdfium2 import raw as pdfium

from evidence_engine.documents.reading.blocks import CELL, CantReadError, clean
from evidence_engine.documents.reading.layout import ITEM, Line

SPLIT = "\x02"  # the library's sign for a word that goes on in the next line


@dataclass
class Letter:
    sign: str
    left: float
    right: float
    base: float  # the height at which it stands
    apart: bool  # a blank stands in front of it


@dataclass
class Pages:
    """What came out of a PDF."""

    lines: list[Line]
    many: int
    pictures: int  # pages that show something, but have no text: we can't read those


def read(file: bytes, most_pages: int) -> Pages:
    try:
        document = pypdfium2.PdfDocument(file)
    except pypdfium2.PdfiumError as error:
        locked = error.err_code == pdfium.FPDF_ERR_PASSWORD
        raise CantReadError("locked" if locked else "damaged") from error
    if len(document) > most_pages:
        raise CantReadError("too_many_pages")
    lines, pictures = [], 0
    for number in range(1, len(document) + 1):
        try:
            page = document[number - 1]
            found = list(_lines(page, number))
            pictures += not found and next(page.get_objects(max_depth=3), None) is not None
        except pypdfium2.PdfiumError:  # one damaged page, among good ones
            found = []
            pictures += 1
        lines += found
    return Pages(lines, len(document), pictures)


def _lines(page: pypdfium2.PdfPage, number: int) -> Iterator[Line]:
    text = page.get_textpage()
    start, low, end, high = page.get_bbox()
    for letters, look, split in _runs(text.raw):
        size, font, turned = look
        bottom, top = (-end, -start) if turned else (low, high)
        base = median(letter.base for letter in letters)
        yield Line(
            page=number,
            text=clean(_spaced(letters, size)),
            split=split,
            left=min(letter.left for letter in letters),
            right=max(letter.right for letter in letters),
            base=base,
            size=size,
            font=font,
            turned=turned,
            height=(base - bottom) / ((top - bottom) or 1),
        )


type Look = tuple[float, str, bool]  # size, font, and whether it lies on its side
type Sign = tuple[int, str, bool]  # its number in the page, and whether a blank stands before it


def _runs(text: object) -> Iterator[tuple[list[Letter], Look, bool]]:
    """The letters of each line, what they look like, and whether the last word goes on."""
    many = pdfium.FPDFText_CountChars(text)
    signs: list[Sign] = []
    apart = False
    for at in range(many + 1):
        sign = chr(pdfium.FPDFText_GetUnicode(text, at)) if at < many else "\n"
        if sign in ("\r", "\n", SPLIT):
            parts = [
                (part, look)
                for run, look in _alike(text, signs)
                for part in _parted(text, run, look)
            ]
            for part, look in parts:
                yield part, look, sign == SPLIT and part is parts[-1][0]
            signs, apart = [], False
        elif sign.isspace():
            apart = True
        else:
            signs.append((at, sign, apart))
            apart = False


def _alike(text: object, signs: list[Sign]) -> Iterator[tuple[list[Sign], Look]]:
    """The library makes one line of the title of a page, which stands upright, and a table below
    it that lies on its side. And one of a heading and the text that begins behind it."""
    look = _most(text, signs)
    if look[2]:
        runs = [list(run) for _, run in groupby(signs, lambda sign: _look(text, sign[0])[2])]
    else:
        end = _heading_ends(text, signs)
        runs = [signs[:end], signs[end:]] if end else [signs]
    for run in runs:
        yield run, look if len(runs) == 1 else _most(text, run)


def _heading_ends(text: object, signs: list[Sign]) -> int:
    """ "Materials. All chemicals were": where another look begins, behind the end of a sentence."""
    if not signs:
        return 0
    first, last = _look(text, signs[0][0]), _look(text, signs[-1][0])
    if first == last:
        return 0
    at = next(at for at, sign in enumerate(signs) if _look(text, sign[0]) == last)
    at += signs[at][1] in ".?!"  # that sign may look like the one or the other
    return at if at < len(signs) and signs[at][2] and signs[at - 1][1] in ".?!" else 0


def _most(text: object, signs: list[Sign]) -> Look:
    """A few letters are enough to know the look of a line."""
    looks = Counter(_look(text, at) for at, *_ in signs[:: max(1, len(signs) // 8)])
    return looks.most_common(1)[0][0] if looks else (0, "", False)


def _look(text: object, at: int) -> Look:
    turn = pdfium.FS_MATRIX()
    pdfium.FPDFText_GetMatrix(text, at, turn)
    size = pdfium.FPDFText_GetFontSize(text, at) * math.hypot(turn.c, turn.d)
    name = ctypes.create_string_buffer(128)
    pdfium.FPDFText_GetFontInfo(text, at, name, len(name), ctypes.c_int())
    return round(size, 1), name.value.decode("utf-8", "replace"), abs(turn.b) > abs(turn.a)


def _parted(text: object, signs: list[Sign], look: Look) -> list[list[Letter]]:
    """On a page that lies on its side, the library overlooks where a line ends."""
    size, _, turned = look
    parts: list[list[Letter]] = []
    for at, sign, apart in signs:
        left, right, base = _place(text, at, turned)
        if not parts or abs(base - parts[-1][-1].base) > 0.9 * size:
            parts.append([])
        parts[-1].append(Letter(sign, left, right, base, apart))
    return parts


def _place(text: object, at: int, turned: bool) -> tuple[float, float, float]:
    """Left, right and height of a letter. If it lies on its side, as if somebody had turned the
    page."""
    left, right, bottom, top, x, y = (ctypes.c_double() for _ in range(6))
    pdfium.FPDFText_GetCharBox(text, at, left, right, bottom, top)
    pdfium.FPDFText_GetCharOrigin(text, at, x, y)
    if turned:
        return bottom.value, top.value, -x.value
    return left.value, right.value, y.value


def _spaced(letters: list[Letter], size: float) -> str:
    """With a blank between two words, and a mark between two cells of a table."""
    words, before = "", letters[0]
    for letter in letters:
        gap = letter.left - before.right
        number = words.isdigit() and len(words) < 3 and letter.sign.isalpha()  # "2    Payment"
        number = number or (len(words) < 10 and ITEM.fullmatch(words + " "))
        if gap > 1.2 * size and not number:
            words += CELL  # a wide gap, and not the one behind "2.1" or the dot of a list
        elif letter.apart or gap > size:
            words += " "
        words += letter.sign
        before = letter
    return words.strip()
