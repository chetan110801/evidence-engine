"""What the text of a file is made of, whatever kind of file it was."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

CELL = "\t"  # between two cells of a table
ROW = "\n"  # between two rows

_SIGNS = {0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl", 0xFB05: "st"}
_SIGNS |= {0xFB06: "st", 0xA0: " ", 0xAD: "", 0x200B: "", 0xFEFF: "", 0xF0B7: "•", 0xF0A7: "•"}
# Signs that show nothing, halves of a sign, and those that every font fills as it likes. Postgres
# can't keep the first ones, and nobody could quote any of them.
_NOTHING = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff\ue000-\uf8ff\ufffe\uffff]")


@dataclass(frozen=True)
class Block:
    """A heading, a paragraph or a table. They come in the order of reading."""

    kind: Literal["heading", "text", "table"]
    text: str
    page: int | None = None  # where it begins. None: this kind of file has no pages
    level: int = 0  # of a heading. 1 is the highest
    breaks: tuple[tuple[int, int], ...] = ()  # at this place of the text, that page begins


class CantReadError(Exception):
    """The file is at fault. One word says how, and the page has the sentence for it."""


def clean(text: str) -> str:
    """An "ü" can be one sign, or a "u" and two dots. Who searches or quotes writes the first."""
    return unicodedata.normalize("NFC", _NOTHING.sub("", text.translate(_SIGNS)))
