"""What Word knows and doesn't write down: headings, numbers of clauses, what was moved away."""

import io
import zipfile

import pytest

from evidence_engine.documents.reading import word
from evidence_engine.documents.reading.blocks import Block, CantReadError
from tests.files import a_word_file, paragraph, table

LISTS = """
<w:abstractNum w:abstractNumId="7">
  <w:lvl w:ilvl="0"><w:start w:val="4"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>
  <w:lvl w:ilvl="1"><w:numFmt w:val="decimal"/><w:lvlText w:val="%1.%2"/></w:lvl>
  <w:lvl w:ilvl="2"><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="(%3)"/></w:lvl>
</w:abstractNum>
<w:abstractNum w:abstractNumId="8">
  <w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="&#xF0B7;"/></w:lvl>
</w:abstractNum>
<w:num w:numId="1"><w:abstractNumId w:val="7"/></w:num>
<w:num w:numId="2"><w:abstractNumId w:val="8"/></w:num>
<w:num w:numId="3"><w:abstractNumId w:val="7"/>
  <w:lvlOverride w:ilvl="0"><w:startOverride w:val="4"/></w:lvlOverride></w:num>
"""


def style(name, title, more="", based=""):
    said = f'<w:name w:val="{title}"/><w:basedOn w:val="{based}"/><w:pPr>{more}</w:pPr>'
    return f'<w:style w:styleId="{name}">{said}</w:style>'


def in_list(number, deep=0):
    return f'<w:numPr><w:ilvl w:val="{deep}"/><w:numId w:val="{number}"/></w:numPr>'


def read(*body, **parts):
    return word.read(a_word_file(*body, **parts))


def texts(*body, **parts):
    return [block.text for block in read(*body, **parts)]


def test_headings_come_from_the_styles_of_the_file():
    styles = [
        style("a", "Title"),
        style("b", "heading 2"),
        style("c", "Our own style", based="b"),
        style("d", "Clause", '<w:outlineLvl w:val="2"/>'),
        style("e", "Normal"),
        style("f", "f", based="g") + style("g", "g", based="f"),  # based on each other
    ]
    found = read(*[paragraph(name, name) for name in "abcdefx"], styles="".join(styles))
    assert [(block.text, block.kind, block.level) for block in found] == [
        ("a", "heading", 1),
        ("b", "heading", 2),
        ("c", "heading", 2),
        ("d", "heading", 3),
        *[(name, "text", 0) for name in "efx"],
    ]


def test_a_paragraph_can_say_itself_that_it_is_a_heading():
    [yes, no] = read(
        paragraph("Rent", more='<w:outlineLvl w:val="1"/>'),
        paragraph("The rent is due.", "b", more='<w:outlineLvl w:val="9"/>'),
        styles=style("b", "heading 2"),
    )
    assert (yes.kind, yes.level, no.kind) == ("heading", 2, "text")


def test_a_whole_paragraph_in_a_style_for_headings_is_a_text():
    [long] = read(paragraph("The rent is due. " * 20, "b"), styles=style("b", "heading 2"))
    assert long.kind == "text"


def test_without_styles_a_short_bold_line_is_a_heading():
    found = read(
        paragraph("LEASE"),
        paragraph("Rent and interest", bold=True),
        paragraph("Paid by the third day.", bold=True),
        paragraph("Mary Miller"),
        paragraph("1234", bold=True),
    )
    kinds = [(block.kind, block.level) for block in found]
    assert kinds == [("heading", 1), ("heading", 2), ("text", 0), ("text", 0), ("text", 0)]


def test_with_styles_bold_is_only_bold():
    [_, bold] = read(
        paragraph("Lease", "a"), paragraph("Rent", bold=True), styles=style("a", "Title")
    )
    assert bold.kind == "text"


def test_the_numbers_of_clauses_are_counted_as_word_does_it():
    levels = [0, 1, 1, 2, 2, 0, 1, 2]
    body = [paragraph("x", more=in_list(1, deep)) for deep in levels]
    assert [text.removesuffix(" x") for text in texts(*body, numbering=LISTS)] == [
        *("4.", "4.1", "4.2", "(a)", "(b)"),
        *("5.", "5.1", "(a)"),
    ]


def test_a_list_can_begin_again_and_another_goes_on():
    body = [paragraph("x", more=in_list(number)) for number in (1, 2, 1, 3, 1, 99)]
    assert texts(*body, numbering=LISTS) == ["4. x", "• x", "5. x", "4. x", "6. x", "x"]


def test_a_number_can_come_from_the_style():
    found = read(
        paragraph("Rent", "a"),
        paragraph("Interest", "b"),
        styles=style("a", "heading 1", in_list(1)) + style("b", "heading 2", in_list(1, 1)),
        numbering=LISTS,
    )
    assert found == [
        Block("heading", "4. Rent", level=1),
        Block("heading", "4.1 Interest", level=2),
    ]


@pytest.mark.parametrize(
    ("count", "form", "written"),
    [
        (28, "lowerLetter", "bb"),
        (3, "upperLetter", "C"),
        (14, "lowerRoman", "xiv"),
        (1999, "upperRoman", "MCMXCIX"),
        (3, "decimal", "3"),
        (3, "none", ""),
    ],
)
def test_signs_that_count(count, form, written):
    assert word._counted(count, form) == written


def test_a_table_is_a_table_and_a_frame_is_none():
    rows = table(["Month", "Rent"], ["May", " 900\u00a0 "], ["", ""])
    assert read(rows) == [Block("table", "Month\tRent\nMay\t900")]
    assert read(table(["The rent is due."])) == [Block("text", "The rent is due.")]


def test_nothing_is_lost_and_nothing_comes_twice():
    said = "<w:r><w:t>{}</w:t></w:r>"
    box = f"<w:txbxContent>{paragraph('In a box')}</w:txbxContent>"
    copies = f"<mc:Choice>{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback>"
    changed = (
        f"<w:p>{said.format('The rent is ')}<w:del><w:r><w:delText>800</w:delText></w:r></w:del>"
        f"<w:ins>{said.format('900')}</w:ins><w:moveFrom>{said.format(' in cash')}</w:moveFrom>"
        "<w:r><w:tab/><w:t>a month,</w:t><w:br/>"
        "<w:t>long</w:t><w:noBreakHyphen/><w:t>term</w:t></w:r></w:p>"
    )
    around = f"<w:p><w:r><mc:AlternateContent>{copies}</mc:AlternateContent></w:r></w:p>"
    control = f"<w:sdt><w:sdtContent>{paragraph('In a form')}</w:sdtContent></w:sdt>"
    assert texts(changed, around, control) == [
        "The rent is 900 a month,\nlong-term",
        "In a box",
        "In a form",
    ]


def test_notes_and_titles_of_pages_come_once_behind_the_text():
    parts = {
        "header1": paragraph("Lease, version 3"),
        "header2": paragraph("Lease, version 3"),
        "footer1": paragraph("7"),
        "footnotes": f"<w:footnote>{paragraph('Paid in cash.')}</w:footnote>",
    }
    assert texts(paragraph("The rent"), **parts) == [
        "The rent",
        "Paid in cash.",
        "Lease, version 3",
    ]


def test_a_file_that_grows_without_end_is_stopped(monkeypatch):
    monkeypatch.setattr(word, "MOST", 500)
    assert texts(paragraph("a" * 100))
    with pytest.raises(CantReadError, match="too_many_pages"):
        read(paragraph("a" * 501))


def test_a_file_with_a_password():
    file = bytearray(a_word_file(paragraph("The rent")))
    for place, sign in ((6, b"PK\x03\x04"), (8, b"PK\x01\x02")):
        at = -1
        while (at := file.find(sign, at + 1)) >= 0:
            file[at + place] |= 1  # "this part needs a password"
    with pytest.raises(CantReadError, match="locked"):
        word.read(bytes(file))


def test_a_file_without_a_text():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as file:
        file.writestr("word/other.xml", "<x/>")
    assert word.read(out.getvalue()) == []
