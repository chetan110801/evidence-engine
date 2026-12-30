"""A Word file (.docx), turned into headings, paragraphs and tables.

It's a zip with XML in it. Unlike a PDF, it says what's a heading and what's a table. It doesn't
know its pages: those only come about when it's printed.

Word writes the numbers of clauses ("5.2") by itself. They aren't in the text, only the rule for
them, so they are counted here. Otherwise nobody could ask for clause 5.2.
"""

import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from xml.etree import ElementTree
from xml.etree.ElementTree import Element

from evidence_engine.documents.reading.blocks import CELL, ROW, Block, CantReadError, clean

MOST = 60_000_000  # bytes of one part of the file, unpacked
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# What was moved away, and the second copy of a text box for old versions of Word.
_SKIPPED = {
    f"{W}moveFrom",
    "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback",
}
_BOX = f"{W}txbxContent"
_ROMAN = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l")]
_ROMAN += [(40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]


def read(file: bytes) -> list[Block]:
    try:
        with zipfile.ZipFile(io.BytesIO(file)) as parts:
            names = sorted(parts.namelist())
            body = _part(parts, "word/document.xml")
            word = _Word(_part(parts, "word/styles.xml"), _part(parts, "word/numbering.xml"))
            blocks = list(word.blocks(body.find(f"{W}body") if body is not None else None))
            # What stands at the edge of every page, and below them. Once, behind the text.
            edges = [name for name in names if re.fullmatch(r"word/(header|footer)\d*\.xml", name)]
            notes = ["word/footnotes.xml", "word/endnotes.xml"]
            seen = set[str]()
            for name in [*notes, *edges]:
                for block in word.blocks(_part(parts, name)):
                    if block.text not in seen and re.search(r"[^\W\d]", block.text):
                        seen.add(block.text)
                        blocks.append(Block("text", block.text))
    except (zipfile.BadZipFile, ElementTree.ParseError, NotImplementedError, EOFError) as error:
        raise CantReadError("damaged") from error
    except RuntimeError as error:  # zipfile says so if a part needs a password
        raise CantReadError("locked") from error
    return blocks


def _part(parts: zipfile.ZipFile, name: str) -> Element | None:
    if name not in parts.namelist():
        return None
    with parts.open(name) as part:
        content = part.read(MOST + 1)
    if len(content) > MOST:
        raise CantReadError("too_many_pages")
    return ElementTree.fromstring(content)  # noqa: S314 (this process may take little memory)


def _value(node: Element | None, path: str) -> str | None:
    found = node.find(path) if node is not None else None
    return found.get(f"{W}val") if found is not None else None


@dataclass
class _Style:
    level: int | None  # of a heading
    list: tuple[str | None, str | None]  # which list, and how deep in it


@dataclass
class _Level:
    """One level of a list: "%1.%2" makes "5.2"."""

    form: str
    start: int
    signs: str


@dataclass
class _Word:
    styles_part: Element | None
    lists_part: Element | None
    counts: dict[str, dict[int, int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.styles = self._styles()
        self.lists = self._lists()

    def _styles(self) -> dict[str, _Style]:
        if self.styles_part is None:
            return {}
        nodes = {node.get(f"{W}styleId", ""): node for node in self.styles_part.iter(f"{W}style")}
        return {name: self._style(nodes, name) for name in nodes}

    def _style(self, nodes: dict[str, Element], name: str | None) -> _Style:
        """A style takes over what it doesn't say itself from the one that it's based on."""
        level: int | None = None
        which: str | None = None
        deep: str | None = None
        for _ in range(12):  # two of them could be based on each other
            node = nodes.get(name or "")
            if node is None:
                break
            title = (_value(node, f"{W}name") or "").lower()
            outline = _value(node, f"{W}pPr/{W}outlineLvl")
            if level is None:
                if found := re.fullmatch(r"heading (\d)", title):
                    level = int(found[1])
                elif title == "title":
                    level = 1
                elif outline and outline.isdigit() and int(outline) < 9:
                    level = int(outline) + 1
            which = which or _value(node, f"{W}pPr/{W}numPr/{W}numId")
            deep = deep or _value(node, f"{W}pPr/{W}numPr/{W}ilvl")
            name = _value(node, f"{W}basedOn")
        return _Style(level, (which, deep))

    def _lists(self) -> dict[str, tuple[str, dict[int, _Level]]]:
        """For each list the rule that it follows. Two lists with one rule count together."""
        if self.lists_part is None:
            return {}
        rules = {}
        for node in self.lists_part.iter(f"{W}abstractNum"):
            levels = {}
            for level in node.iter(f"{W}lvl"):
                start = _value(level, f"{W}start") or "1"
                levels[int(level.get(f"{W}ilvl", "0"))] = _Level(
                    form=_value(level, f"{W}numFmt") or "decimal",
                    start=int(start) if start.isdigit() else 1,
                    signs=_value(level, f"{W}lvlText") or "",
                )
            rules[node.get(f"{W}abstractNumId")] = levels
        lists = {}
        for node in self.lists_part.iter(f"{W}num"):
            rule = _value(node, f"{W}abstractNumId") or ""
            again = node.find(f"{W}lvlOverride/{W}startOverride") is not None
            name = node.get(f"{W}numId", "")
            lists[name] = (f"{rule}/{name}" if again else rule, rules.get(rule, {}))
        return lists

    def blocks(self, top: Element | None) -> Iterator[Block]:
        if top is None:
            return
        found = list(self._found(top))
        styled = any(block.kind == "heading" for block, _ in found)
        for block, loud in found:
            # Many contracts have no headings for Word, only bold lines and capitals.
            if not styled and loud and block.kind == "text":
                block = Block("heading", block.text, level=1 if block.text.isupper() else 2)
            yield block

    def _found(self, top: Element) -> Iterator[tuple[Block, bool]]:
        for node in top:
            if node.tag == f"{W}p":
                yield from self._paragraph(node)
            elif node.tag == f"{W}tbl":
                yield from self._table(node)
            elif node.tag not in _SKIPPED:
                yield from self._found(node)

    def _paragraph(self, node: Element) -> Iterator[tuple[Block, bool]]:
        boxes: list[Element] = []
        text = _tidy("".join(_said(node, boxes)))
        if text:
            style = self.styles.get(_value(node, f"{W}pPr/{W}pStyle") or "")
            number = self._number(node, style)
            outline = _value(node, f"{W}pPr/{W}outlineLvl")
            level = style.level if style else None
            if outline and outline.isdigit():
                level = int(outline) + 1 if int(outline) < 9 else None
            if number:
                text = f"{number} {text}"
            if level and len(text) <= 300:
                yield Block("heading", text.replace(ROW, " "), level=level), False
            else:
                yield Block("text", text), _loud(node, text)
        for box in boxes:
            yield from self._found(box)

    def _table(self, node: Element) -> Iterator[tuple[Block, bool]]:
        rows = []
        for row in node.iter(f"{W}tr"):
            cells = [
                " ".join(_tidy("".join(_said(p, []))).replace(ROW, " ") for p in cell.iter(f"{W}p"))
                for cell in row.iter(f"{W}tc")
            ]
            rows.append([" ".join(cell.split()) for cell in cells])
        if max(map(len, rows), default=0) < 2:  # a frame around some text
            for cell in node.iter(f"{W}tc"):
                yield from self._found(cell)
        elif text := ROW.join(CELL.join(row) for row in rows if any(row)):
            yield Block("table", text), False

    def _number(self, node: Element, style: _Style | None) -> str:
        """What Word writes in front of this paragraph: "5.2", "(b)" or a dot."""
        which, deep = style.list if style else (None, None)
        which = _value(node, f"{W}pPr/{W}numPr/{W}numId") or which
        deep = _value(node, f"{W}pPr/{W}numPr/{W}ilvl") or deep or "0"
        rule, levels = self.lists.get(which or "", ("", {}))
        at = int(deep) if deep.isdigit() else 0
        if at not in levels:
            return ""
        if levels[at].form == "bullet":
            return "•"
        counts = self.counts.setdefault(rule, {})
        counts[at] = counts.get(at, levels[at].start - 1) + 1
        for deeper in [level for level in counts if level > at]:
            del counts[deeper]

        def written(found: re.Match[str]) -> str:
            level = int(found[1]) - 1
            if level not in levels:
                return ""
            count = counts.setdefault(level, levels[level].start)
            return _counted(count, levels[level].form)

        return re.sub(r"%(\d)", written, levels[at].signs).strip()


def _said(node: Element, boxes: list[Element]) -> Iterator[str]:
    """The words of a paragraph. A text box inside it is a text of its own."""
    for child in node:
        if child.tag == _BOX:
            boxes.append(child)
        elif child.tag == f"{W}t":
            yield child.text or ""
        elif child.tag == f"{W}tab":
            yield " "
        elif child.tag in (f"{W}br", f"{W}cr"):
            yield ROW
        elif child.tag == f"{W}noBreakHyphen":
            yield "-"
        elif child.tag not in _SKIPPED and child.tag != f"{W}pPr":
            yield from _said(child, boxes)


def _tidy(text: str) -> str:
    lines = (" ".join(line.split()) for line in clean(text).split(ROW))
    return ROW.join(line for line in lines if line)


def _loud(node: Element, text: str) -> bool:
    """A short line, all of it bold or in capitals."""
    if len(text) > 120 or text.endswith((".", ",", ";", ":")) or not re.search(r"[^\W\d]", text):
        return False
    runs = [run for run in node.iter(f"{W}r") if run.find(f"{W}t") is not None]
    bold = [run.find(f"{W}rPr/{W}b") for run in runs]
    off = ("0", "false")
    return text.isupper() or all(b is not None and b.get(f"{W}val") not in off for b in bold)


def _counted(count: int, form: str) -> str:
    if form in ("lowerLetter", "upperLetter"):  # a ... z, aa ... zz
        letter = chr(ord("a") + (count - 1) % 26) * ((count - 1) // 26 + 1)
        return letter.upper() if form == "upperLetter" else letter
    if form in ("lowerRoman", "upperRoman"):
        roman = ""
        for worth, sign in _ROMAN:
            roman += sign * (count // worth)
            count %= worth
        return roman.upper() if form == "upperRoman" else roman
    return "" if form == "none" else str(count)
