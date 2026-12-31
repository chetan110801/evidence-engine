"""PDFs and Word files for the tests, made on the spot. So a test can say exactly what's in them."""

import ctypes
import io
import textwrap
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass

import pypdfium2
from pypdfium2 import raw

TEXT, BOLD, ITALIC = "Times-Roman", "Times-Bold", "Times-Italic"
WIDTH, HEIGHT = 595, 842  # A4, in points


@dataclass
class Put:
    """Some words at a place of a page. Height 0 is its lower edge."""

    words: str
    left: float
    height: float
    size: float = 10
    font: str = TEXT
    turned: bool = False


def page(*parts: str, top: str = "", bottom: str = "", signs: int = 90) -> list[Put]:
    """A page as in a report. A part that begins with "# " is a heading."""
    lines = [Put(top, 72, 800, 8)] if top else []
    height = 740.0
    for part in parts:
        heading = part.startswith("# ")
        for line in textwrap.wrap(part.removeprefix("# "), signs, break_long_words=False):
            lines.append(Put(line, 72, height, *((14, BOLD) if heading else (10, TEXT))))
            height -= 12
        height -= 10
    return [*lines, Put(bottom, 290, 40, 8)] if bottom else lines


def a_pdf(*pages: Sequence[Put], pictures: int = 0) -> bytes:
    """`pictures`: so many pages at the end show something, but have no text."""
    document = pypdfium2.PdfDocument.new()
    names = (TEXT, BOLD, ITALIC)
    fonts = {name: raw.FPDFText_LoadStandardFont(document, name.encode()) for name in names}
    for lines in [*pages, *[None] * pictures]:
        paper = document.new_page(WIDTH, HEIGHT)
        if lines is None:
            picture = raw.FPDFPageObj_CreateNewRect(50, 50, 400, 600)
            raw.FPDFPath_SetDrawMode(picture, raw.FPDF_FILLMODE_ALTERNATE, True)
            raw.FPDFPage_InsertObject(paper, picture)
        for line in lines or []:
            words = raw.FPDFPageObj_CreateTextObj(document, fonts[line.font], line.size)
            letters = ctypes.create_string_buffer(line.words.encode("utf-16-le") + b"\0\0")
            raw.FPDFText_SetText(words, ctypes.cast(letters, raw.FPDF_WIDESTRING))
            turn = (0, 1, -1, 0) if line.turned else (1, 0, 0, 1)
            raw.FPDFPageObj_Transform(words, *turn, line.left, line.height)
            raw.FPDFPage_InsertObject(paper, words)
        raw.FPDFPage_GenerateContent(paper)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def a_locked_pdf() -> bytes:
    """It says that it needs a password, and no password fits."""
    parts = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 99 99]>>",
        b"<</Filter/Standard/V 1/R 2/P -4/O<%s>/U<%s>>>" % (b"41" * 32, b"42" * 32),
    ]
    file, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(file))
        file += b"%d 0 obj%sendobj\n" % (number, part)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    end = b"trailer<</Size 5/Root 1 0 R/Encrypt 4 0 R/ID[<41><41>]>>\nstartxref\n%d\n%%%%EOF"
    return file + b"xref\n0 5\n0000000000 65535 f \n" + table + end % len(file)


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
W += ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def paragraph(words: str, style: str = "", bold: bool = False, more: str = "") -> str:
    """`more`: what else Word says about it, such as its list."""
    said = f'<w:pStyle w:val="{style}"/>' if style else ""
    look = "<w:rPr><w:b/></w:rPr>" if bold else ""
    return f"<w:p><w:pPr>{said}{more}</w:pPr><w:r>{look}<w:t>{words}</w:t></w:r></w:p>"


def table(*rows: Sequence[str]) -> str:
    cells = ("".join(f"<w:tc>{paragraph(cell)}</w:tc>" for cell in row) for row in rows)
    return f"<w:tbl>{''.join(f'<w:tr>{row}</w:tr>' for row in cells)}</w:tbl>"


def a_word_file(*body: str, **parts: str) -> bytes:
    """`parts`: other files in it, for example styles="..." for word/styles.xml."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("[Content_Types].xml", "<Types/>")
        text = f"<w:document {W}><w:body>{''.join(body)}</w:body></w:document>"
        file.writestr("word/document.xml", text)
        for name, content in parts.items():
            file.writestr(f"word/{name}.xml", f"<w:{name} {W}>{content}</w:{name}>")
    return out.getvalue()
