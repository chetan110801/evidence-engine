"""From lines to headings, paragraphs and tables. Each rule of layout.py has a test that fails
without it."""

import textwrap

import pytest

from evidence_engine.documents.reading.blocks import Block
from evidence_engine.documents.reading.layout import Line, blocks

LONG = (
    "The tenant pays the rent on the third day of each month at the latest. If the payment comes"
    " later, the landlord may ask for interest, and after two months also for the keys. Nothing"
    " in this part changes the duties that the law gives to both of them, and a written notice is"
    " needed in every case before one of them may end the contract early"
)


def line(words, height, left=50, right=300, size=10, font="Text", page=1, **more):
    place = {"left": left, "right": right, "base": height, "height": height / 800}
    return Line(page, words, size=size, font=font, **place, **more)  # ty: ignore[invalid-argument-type]


def column(words, top, *, full=False, **more):
    """A paragraph in a column. Each of its lines reaches the edge, except for the last one."""
    rows = textwrap.wrap(words, 50, break_on_hyphens=False)
    found = [line(row, top - 12 * at, **more) for at, row in enumerate(rows)]
    found[-1].right = 300 if full else 150
    return found


def read(*parts):
    lines = [one for part in parts for one in (part if isinstance(part, list) else [part])]
    return list(blocks(lines))


def texts(found, kind=None):
    return [block.text for block in found if kind in (None, block.kind)]


def only(found):
    [block] = found
    return block.text


def test_nothing_is_nothing():
    assert read() == []
    assert read(line("", 700)) == []


def test_lines_become_paragraphs():
    found = read(column(f"{LONG}.", 700), column(f"Second. {LONG}.", 560))
    assert found == [Block("text", f"{LONG}.", 1), Block("text", f"Second. {LONG}.", 1)]


def test_a_paragraph_ends_where_a_line_ends_early():
    """Without a gap between them, only the short last line shows it."""
    first = column(f"{LONG} now.", 700)
    second = column(f"Second. {LONG}.", first[-1].base - 12)
    assert texts(read(first, second)) == [f"{LONG} now.", f"Second. {LONG}."]


def test_a_sentence_goes_on_behind_a_page_with_its_title_its_number_and_a_figure():
    found = read(
        line("Lease 2026 · Draft", 790, size=8),
        column(LONG, 230, full=True),
        line("1", 30, size=8),
        line("Lease 2026 · Draft", 790, size=8, page=2),
        line("keys", 700, right=70, size=7, font="Label", page=2),
        line("doors", 650, left=200, right=230, size=7, font="Label", page=2),
        line("Figure 1. Where the keys are", 600, size=8, page=2),
        column(f"and only then. {LONG}.", 500, page=2),
        line("2", 30, size=8, page=2),
        line("Lease 2026 · Draft", 790, size=8, page=3),
        line("3", 30, size=8, page=3),
    )
    whole = f"{LONG} and only then. {LONG}."
    [text] = [block for block in found if LONG in block.text]
    assert (text.text, text.page, text.breaks) == (whole, 1, ((len(LONG) + 1, 2),))
    # What repeats is there once. The labels stand together, with the name of their figure.
    assert texts(found) == [
        "Lease 2026 · Draft",
        whole,
        "1",
        "keys\ndoors\nFigure 1. Where the keys are",
    ]


def test_a_title_in_the_letters_of_the_text_doesnt_get_into_a_sentence():
    pages = [
        [
            line(f"Lease of the house · page {n}", 790, right=170, page=n),
            *column(f"{word} {LONG}", 600, full=True, page=n),
        ]
        for n, word in enumerate(("First", "second", "third"), 1)
    ]
    found = read(*pages)
    whole = f"First {LONG} second {LONG} third {LONG}"
    assert texts(found) == ["Lease of the house · page 1", whole]


@pytest.mark.parametrize(
    ("words", "size", "kept"),
    [
        ("Question {}", 14, 3),  # one on each page, in an exercise sheet
        ("The Lease Review {}", 11, 1),  # the title of a journal, a bit larger than its text
        ("{}", 14, 1),  # the number of a page, in large letters
        ("Lease 2026", 14, 1),
        ("Lease 2026 | {}", 8, 1),
    ],
)
def test_a_heading_that_counts_with_the_pages_isnt_the_number_of_the_page(words, size, kept):
    pages = [
        [
            line(words.format(n), 780, right=120, size=size, page=n),
            *column(f"{LONG}.", 680, page=n),
        ]
        for n in (1, 2, 3)
    ]
    found = [text for text in texts(read(*pages)) if LONG not in text]
    assert found == [words.format(n) for n in (1, 2, 3)][:kept]


def test_the_last_row_of_a_table_on_each_page_isnt_the_number_of_the_page():
    rows = [
        line(f"{a}\t{b}", 40, page=n) for n, (a, b) in enumerate([(12, 90), (7, 31), (55, 8)], 1)
    ]
    found = read(*[[*column(f"{LONG}.", 700, page=n), row] for n, row in enumerate(rows, 1)])
    assert texts(found, "table") == ["12\t90", "7\t31", "55\t8"]


def test_headings_are_what_looks_different_and_stands_above_a_text():
    """None of them has more space below it than two lines of the text."""
    found = read(
        line("Lease", 780, right=100, size=18),
        line("PAYMENT", 762, right=110, font="Bold"),
        line("The rent and its interest", 750, right=170, font="Bold"),
        line("In a year", 738, right=90, font="Italic"),
        column(f"{LONG}.", 726),
        line("2.4 Keys", 630, right=100),
        column(f"{LONG}.", 618),
        line("RETURN", 520, right=100),
        column(f"{LONG}.", 508),
        line("Signed", 414, right=100, size=13),
        column(f"{LONG}.", 402),
    )
    headings = [(block.text, block.level) for block in found if block.kind == "heading"]
    assert headings == [
        ("Lease", 1),
        ("PAYMENT", 3),
        ("The rent and its interest", 5),
        ("In a year", 6),
        ("2.4 Keys", 2),
        ("RETURN", 4),
        ("Signed", 2),
    ]


def test_a_heading_with_which_a_paragraph_begins():
    """The text goes on in the same line. In papers and contracts that's as common as a heading on
    a line of its own."""
    first, *more = column(f"Whoever pays. {LONG}.", 700)
    first.left = 120
    rest, *others = column(f"Nobody has. {LONG}.", 560)
    rest.left = 180
    found = read(
        line("Payment", 745, right=100, size=14, font="Bold"),
        line("The rent, and what may be asked for if it doesn't", 712, font="Bold"),
        line("come in time.", 700, right=118, font="Bold"),
        [first, *more],
        line("2.1 Keys and doors.", 560, right=170, font="Bold", size=11),
        [rest, *others],
    )
    assert [(block.kind, block.level) for block in found] == [
        ("heading", 1),
        ("heading", 2),  # below all others
        ("text", 0),
        ("heading", 2),  # as its number says
        ("text", 0),
    ]
    assert texts(found)[1:3] == [
        "The rent, and what may be asked for if it doesn't come in time.",
        f"Whoever pays. {LONG}.",
    ]


@pytest.mark.parametrize(
    ("words", "font", "goes_on"),
    [
        ("Law of the House.", "Italic", "2016, 354, 12"),  # a magazine, among the sources
        ("Figure 2.", "Bold", "Where the keys are"),
        ("Table 2.", "Bold", "What the keys cost"),
        ("Baker RJ, Smith A. 1978b.", "Bold", "The rent of a house"),  # who wrote it, and when
        ("4.", "Bold", "The keys are ours"),
        ("• Keys.", "Bold", "They are ours"),
        ("The rent of the house", "Bold", "is due"),
        ("Mary said so.", "Text", "And so did Ada"),  # nothing looks different
    ],
)
def test_words_that_look_different_and_are_no_heading(words, font, goes_on):
    first, *more = column(f"{goes_on}. {LONG}.", 700)
    first.left = 150
    found = read(line(words, 700, right=147, font=font), first, more)
    assert texts(found, "heading") == []
    assert found[0].text.startswith(f"{words} {goes_on}")


def test_a_source_and_its_magazine_are_no_heading():
    title = line("13. Jones wrote about the lease of a house.", 400, right=205)
    magazine = line("Journal of Law, and so on.", 400, left=210, right=300, font="Italic")
    found = read(column(f"{LONG}.", 700), title, magazine)
    assert texts(found, "heading") == []


def test_numbered_headings_below_each_other():
    found = read(
        line("2 Payment", 760, right=110, size=12, font="Bold"),
        line("2.1 The rent of a month", 738, right=190, size=12, font="Bold"),
        column(f"{LONG}.", 720),
        line("3 Keys", 620, right=90, size=12, font="Bold"),
        line("3.1 The keys of the house", 598, right=200, size=12, font="Bold"),
        column(f"{LONG}.", 580),
    )
    headings = [(block.text, block.level) for block in found if block.kind == "heading"]
    assert headings == [
        ("2 Payment", 1),
        ("2.1 The rent of a month", 2),
        ("3 Keys", 1),
        ("3.1 The keys of the house", 2),
    ]


@pytest.mark.parametrize("before", [LONG, "The first tests with them were all made"])
def test_the_middle_of_a_paragraph_is_no_heading(before):
    begun = column(before, 700, full=True)
    first, *more = column(f"That's how it is. {LONG}.", begun[-1].base - 12)
    first.left = 150
    found = read(begun, line("in vitro.", first.base, right=147, font="Italic"), first, more)
    assert only(found) == f"{before} in vitro. That's how it is. {LONG}."


def test_headings_that_look_like_the_head_of_a_table():
    """There are more labels than headings. But a label doesn't stand above a text."""
    look = {"right": 110, "size": 8, "font": "Bold"}  # and smaller than the text
    parts = [
        [line(word, 780 - 130 * n, **look), *column(f"{LONG}.", 768 - 130 * n)]
        for n, word in enumerate(("Rent", "Keys", "Doors"))
    ]
    labels = [line(f"Part {n}", 380 - 40 * n, **look) for n in range(6)]
    found = read(*parts, labels)
    assert texts(found, "heading") == ["Rent", "Keys", "Doors"]
    # A single one may be a label that stands above a text by chance.
    assert texts(read(parts[0], labels), "heading") == []


def test_a_heading_of_two_lines_is_one():
    long = ["What the tenant and the landlord may do when the", "other one doesn't answer"]
    found = read(
        line(long[0], 760, right=295, size=12, font="Bold"),
        line(long[1], 746, right=180, size=12, font="Bold"),
        column(f"{LONG}.", 725),
    )
    assert texts(found, "heading") == [" ".join(long)]


def test_what_looks_like_a_heading_and_isnt_one():
    labels = [line(f"Part {n}", 780 - 40 * n, right=90, size=12, font="Bold") for n in range(4)]
    sources = [
        line("12. Smith and others wrote about the lease in full.", 430),
        line("Journal of Law 2020, 41", 418, left=75, right=180, font="Italic"),
        *column(f"13. Jones. {LONG}.", 406),
    ]
    found = read(
        labels,
        line("Figure 2. Where the keys are", 640, right=200, font="Bold"),
        column(f"{LONG}.", 625),
        line("Mary said so.", 520, right=120, font="Bold"),
        column(f"{LONG}.", 505),
        sources,
        line("Interest on what is late is", 300, font="Bold"),
        column(f"due. {LONG}.", 288),
    )
    assert texts(found, "heading") == []
    assert f"Interest on what is late is due. {LONG}." in texts(found)


def test_what_stands_beside_a_paragraph_is_no_part_of_it():
    first = column(f"{LONG}.", 700, full=True)
    beside = column(f"Second. {LONG}.", first[-1].base - 12, left=320, right=570)
    assert texts(read(first, beside)) == [f"{LONG}.", f"Second. {LONG}."]


def test_a_paragraph_that_breaks_off_goes_on_also_behind_a_short_line():
    """Some programs end a page in the middle of a line, and the next word may have a capital."""
    goes_on = column(f"Affiliates have them. {LONG}.", 780, page=2)
    found = only(read(column(f"{LONG}, and such", 700), goes_on))
    assert "early, and such Affiliates have them." in found
    # Not into a new point, and not behind a number. And a short one may simply have ended there.
    for before, behind in [
        (f"{LONG}, and such", column(f"(b) {LONG}.", 780, page=2)),
        (f"{LONG}: 10.1038/12", goes_on),
        ("Packaging and delivery", goes_on),
    ]:
        assert len(read(column(before, 700), behind)) == 2


def test_a_paragraph_doesnt_go_on_behind_a_heading():
    begun = column(LONG, 300, full=True)
    heading = line("Interest", 190, right=100, font="Bold")
    assert len(read(begun, heading, column(f"and so on. {LONG}.", 178))) == 3


def test_a_word_that_was_split_becomes_whole_again():
    rows = [
        line("The develop", 700, split=True),
        line("ment of a long-term lease needs no term of its own, only a long", 688),
        line("breath. A long", 676, split=True),
        line("term lease is what most people want, says the well-", 664),
        line("known handbook. " + LONG, 652),
    ]
    [whole] = texts(read(rows))
    assert whole.startswith(
        "The development of a long-term lease needs no term of its own, only a long breath."
        " A long-term lease is what most people want, says the wellknown handbook."
    )


def test_a_split_word_goes_on_on_the_next_page():
    begun = column(f"{LONG} by the land", 200)
    begun[-1].split = True
    found = read(begun, column(f"lord. {LONG}.", 700, page=2))
    [text] = found
    assert "by the landlord. The tenant" in text.text
    assert text.text[text.breaks[0][0] :].startswith("lord. The tenant")


def test_a_paragraph_goes_on_only_where_it_can():
    """Behind a full line with anything, behind a short one only with a small letter."""
    begun, full = column("Keys are lost, says", 200), column("Keys are lost, says", 200, full=True)
    next_page = {"top": 600, "page": 2}
    assert len(read(begun, column(f"Mary. {LONG}.", **next_page))) == 2
    assert "says mary." in only(read(begun, column(f"mary. {LONG}.", **next_page)))
    assert "says Mary." in only(read(full, column(f"Mary. {LONG}.", **next_page)))
    assert len(read(column(f"{LONG}.", 200, full=True), column(f"Mary. {LONG}.", **next_page))) == 2
    far = column(f"mary. {LONG}.", 600, page=4)
    assert len(read(full, far)) == 2


def test_small_print_goes_on_in_small_print():
    small = {"size": 7, "font": "Small", "full": True}
    found = read(
        column(LONG, 300, full=True),
        column(LONG, 200, **small),
        column(f"text. {LONG}.", 600, page=2),
        column(f"note. {LONG}.", 200, page=2, **small),
    )
    assert texts(found) == [f"{LONG} text. {LONG}.", f"{LONG} note. {LONG}."]


def test_a_table_is_one_block_with_its_name():
    small = {"size": 8, "font": "Small"}
    found = read(
        column(f"{LONG}.", 700),
        line("Table 2. What it costs", 560, right=160, font="Bold"),
        line("Month\tRent\tInterest", 545, **small),
        line("May\t900\t0", 533, **small),
        column(LONG, 500, left=200, **small),
        line("June\t900\t12", 420, **small),
        column(f"Second. {LONG}.", 380),
    )
    [table] = texts(found, "table")
    assert table.startswith("Table 2. What it costs\nMonth\tRent\tInterest\nMay\t900\t0\n")
    assert table.endswith("\nJune\t900\t12")
    assert texts(found, "text") == [f"{LONG}.", f"Second. {LONG}."]


def test_table_2_shows_is_a_sentence():
    begun = column(LONG, 200, full=True)
    found = read(begun, column(f"Table 2 shows it. {LONG}.", 600, page=2))
    assert texts(found) == [f"{LONG} Table 2 shows it. {LONG}."]


def test_two_tables_are_two():
    rows = [line(f"{name}\t1", 0) for name in "abcd"]
    for at, row in enumerate(rows):
        row.base = 500 - 14 * at - (100 if at > 1 else 0)
    found = read(
        column(f"{LONG}.", 700),
        line("Table 1. Rent", 515, right=120),
        rows[:2],
        line("Table 2. Keys", 415, right=120),
        rows[2:],
    )
    assert texts(found, "table") == ["Table 1. Rent\na\t1\nb\t1", "Table 2. Keys\nc\t1\nd\t1"]


def test_each_point_of_a_list_stands_alone():
    points = ["(a) the rent of the whole month, in time;", "(b) the interest;", "(c) the keys."]
    rows = [line(point, 400 - 12 * at) for at, point in enumerate(points)]
    assert texts(read(column(f"{LONG}.", 700), rows))[1:] == points


def test_short_lines_stay_lines():
    lines = [("Mary Miller", 100), ("12 Long Road", 110), ("Bengaluru 560001, in Karnataka", 290)]
    address = [line(words, 400 - 12 * n, right=right) for n, (words, right) in enumerate(lines)]
    found = read(column(f"{LONG}.", 700), address)
    assert texts(found)[1] == "Mary Miller\n12 Long Road\nBengaluru 560001, in Karnataka"


def test_two_parts_of_one_line_stay_one_line():
    parts = [
        line("Rodriguez", 400, right=100),
        line("3", 403, left=100, right=104),
        line(", Farrell", 400, left=104, right=150),
        line("12 May", 400, left=250, right=290),
    ]
    assert texts(read(column(f"{LONG}.", 700), parts))[1] == "Rodriguez3, Farrell\t12 May"
