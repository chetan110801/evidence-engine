"""From a PDF to lines: which letters belong together, and where they stand."""

import pypdfium2
import pytest

from evidence_engine.documents.reading import pdf
from evidence_engine.documents.reading.blocks import CantReadError
from tests.files import BOLD, ITALIC, TEXT, WIDTH, Put, a_pdf, page


def lines(*pages, **more):
    return pdf.read(a_pdf(*pages, **more), 100).lines


def test_a_line_knows_its_place_and_its_letters():
    [one, two] = lines([Put("The rent", 72, 700), Put("Payment", 72, 740, 14, BOLD)])
    assert (one.text, one.page, one.size, one.font) == ("The rent", 1, 10, "Times-Roman")
    assert (two.text, two.size, two.font) == ("Payment", 14, "Times-Bold")
    assert (round(one.left), round(one.base)) == (72, 700)
    assert 100 < one.right < 120
    assert round(one.height, 2) == round(700 / 842, 2)


def test_two_columns_come_one_after_the_other():
    left = [Put(f"left {n}", 72, 700 - 12 * n) for n in range(3)]
    right = [Put(f"right {n}", 320, 700 - 12 * n) for n in range(3)]
    found = [line.text for line in lines([*left, *right])]
    assert found == ["left 0", "left 1", "left 2", "right 0", "right 1", "right 2"]


def test_a_wide_gap_is_the_next_cell_of_a_table():
    [row, second, third, short, clause, words] = lines(
        [
            Put("May", 72, 700),
            Put("900", 200, 700),
            Put("12", 72, 690),
            Put("900", 200, 690),
            Put("1", 72, 680),
            Put("Mary", 110, 680),
            Put("12.5", 200, 680),
            Put("2", 72, 660),
            Put("Payment", 110, 660),
            Put("5.2", 72, 650),
            Put("The rent", 110, 650),
            Put("the rent", 72, 600),
            Put("is due", 107, 600),
        ]
    )
    assert [row.text, second.text, third.text] == ["May\t900", "12\t900", "1 Mary\t12.5"]
    assert short.text == "2 Payment"
    assert clause.text == "5.2 The rent"
    assert words.text == "the rent is due"


def test_the_look_of_a_line_is_that_of_most_of_its_letters():
    parts = [("Rent:", 72, BOLD), ("it is due", 100, TEXT), ("in cash", 138, ITALIC)]
    parts.append(("on the third day", 172, TEXT))
    [line] = lines([Put(words, left, 700, 10, font) for words, left, font in parts])
    assert (line.text, line.font) == ("Rent: it is due in cash on the third day", "Times-Roman")


def test_a_heading_and_the_text_behind_it_are_two_lines():
    def parts(words, font, goes_on, stop="", left=150):
        found = lines([Put(words, 72, 700, 10, font), Put(stop + goes_on, left, 700)])
        return [(line.text, line.font) for line in found]

    text = "All of them were bought in the year before"
    both = [("Materials.", "Times-Bold"), (text, "Times-Roman")]
    assert parts("Materials.", BOLD, text, left=130) == both
    assert parts("Materials", BOLD, f" {text}", stop=".", left=113) == both
    # No sentence ends in front of the text, or the word goes on, or it's one look.
    assert len(parts("Materials", BOLD, text, left=130)) == 1
    assert len(parts("Materials.", BOLD, text, left=116)) == 1
    assert len(parts("Materials.", TEXT, text, left=130)) == 1


def test_a_page_that_lies_on_its_side():
    """A wide table often stands so, below the title of the page. Its lines run from the bottom to
    the top, and the library makes one line of those that stand below the title."""
    words = "of a table that is so wide that it wouldn't fit on a page if it stood upright"
    rows = [f"row {n} {words}" for n in range(30)]
    table = [Put(row, 100 + 14 * n, 60, turned=True) for n, row in enumerate(rows)]
    title, *found = lines([Put("Rent and interest in the year 2026", 72, 800), *table])
    assert title.text == "Rent and interest in the year 2026"
    assert (title.turned, round(title.base)) == (False, 800)
    assert [line.text for line in found] == rows
    assert all(line.turned for line in found)
    # One stands below the other, as if we had turned the page.
    assert found[0].base > found[1].base > found[2].base
    assert round(found[0].height, 2) == round(1 - 100 / WIDTH, 2)


def test_a_word_that_was_split_at_the_end_of_a_line():
    [first, second] = lines([Put("It needs the con-", 72, 700), Put("sent of Mary", 72, 688)])
    assert (first.text, first.split) == ("It needs the con", True)
    assert (second.text, second.split) == ("sent of Mary", False)


def test_signs_that_show_nothing_are_gone(monkeypatch):
    """Many fonts have one sign for "fi", and signs of their own that nobody could type."""
    odd = {ord("#"): 0xFB01, ord("~"): 0x07, ord("$"): 0xE123}
    real = pdf.pdfium.FPDFText_GetUnicode
    monkeypatch.setattr(
        pdf.pdfium, "FPDFText_GetUnicode", lambda text, at: odd.get(real(text, at), real(text, at))
    )
    [line] = lines([Put("The #rst ~rent$", 72, 700)])
    assert line.text == "The first rent"


def test_one_damaged_page_doesnt_cost_the_others(monkeypatch):
    real = pypdfium2.PdfDocument.get_page

    def get_page(document, index):
        if index == 1:
            raise pypdfium2.PdfiumError("Failed to load page.")
        return real(document, index)

    monkeypatch.setattr(pypdfium2.PdfDocument, "get_page", get_page)
    got = pdf.read(a_pdf(page("One"), page("Two"), page("Three")), 100)
    assert [(line.text, line.page) for line in got.lines] == [("One", 1), ("Three", 3)]
    assert (got.many, got.pictures) == (3, 1)


def test_an_empty_page_is_no_picture():
    got = pdf.read(a_pdf(page("One"), [], pictures=1), 100)
    assert (got.many, got.pictures) == (3, 1)


def test_a_book_that_is_too_long_isnt_even_begun(monkeypatch):
    monkeypatch.setattr(pdf, "_lines", None)
    with pytest.raises(CantReadError, match="too_many_pages"):
        pdf.read(a_pdf(*[page("One")] * 4), 3)
