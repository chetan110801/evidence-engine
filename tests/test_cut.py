"""From blocks to passages. What must hold for every document is tried with 200 made-up ones."""

import random
import re

import pytest

from evidence_engine.documents.reading import plain
from evidence_engine.documents.reading.blocks import Block, clean
from evidence_engine.documents.reading.cut import AIM, LEAST, TABLE, cut, where

SENTENCE = (
    "Whoever pays the rent later than on day {} owes interest on it, as J. Smith et al. (2010) say."
)


def text(many, first=0):
    return " ".join(SENTENCE.format(first + n) for n in range(many))


def made_up(seed):
    """A document as it could be: headings, short and long paragraphs, tables, pages."""
    chance = random.Random(seed)  # noqa: S311
    page, made = 1, []
    for number in range(chance.randint(1, 40)):
        page += chance.random() < 0.2
        kind = chance.choices(["heading", "text", "table"], [3, 6, 1])[0]
        if kind == "heading":
            made.append(Block("heading", f"{number}. Part", page, chance.randint(1, 3)))
        elif kind == "table":
            rows = [
                f"row {number} {n}\t{n}\t{'x' * chance.randint(0, 60)}"
                for n in range(chance.randint(2, 120))
            ]
            made.append(Block("table", "\n".join([f"Table {number}. What it costs", *rows]), page))
        else:
            words = text(chance.choice([1, 1, 3, 8, 40]), first=100 * number)
            half = words.find(" ", len(words) // 2) + 1
            breaks = ((half, page + 1),) if chance.random() < 0.3 else ()
            made.append(Block("text", words, page, breaks=breaks))
            page += len(breaks)
    return made


@pytest.mark.parametrize("seed", range(200))
def test_what_holds_for_every_document(seed):
    blocks = made_up(seed)
    passages = list(cut(blocks))

    # Nothing is left out, nothing comes twice, and all of it is in order.
    joined = "".join(passage.text for passage in passages)
    assert "".join(joined.split()) == "".join("".join(block.text for block in blocks).split())

    # No sentence and no row of a table is cut in two.
    for block in blocks:
        parts = (
            block.text.split("\n")
            if block.kind == "table"
            else re.findall(r"Whoever.*?say\.", block.text)
        )
        for part in parts:
            assert any(part.rstrip() in passage.text for passage in passages)

    for passage in passages:
        size = len(passage.text.encode())
        assert size <= TABLE + AIM
        if "\t" not in passage.text:
            assert size <= AIM + LEAST + 200  # and its headings

    # Each heading is marked, stands above something, and names what's below it.
    marked = [
        passage.text[at:].partition("\n")[0]
        for passage in passages
        for at, what, _ in passage.marks
        if what == "heading"
    ]
    assert marked == [block.text for block in blocks if block.kind == "heading"]
    for passage in passages[:-1]:
        assert not passage.text.rpartition("\n")[2].endswith(". Part")


@pytest.mark.parametrize("seed", range(200))
def test_every_word_knows_its_section_and_its_page(seed):
    blocks, section, true = made_up(seed), "", {}
    for block in blocks:
        section = block.text if block.kind == "heading" else section
        for found in re.finditer(r"day \d+|row \d+ \d+|\d+\. Part", block.text):
            before = [page for at, page in block.breaks if at <= found.start()]
            true[found[0]] = section, before[-1] if before else block.page
    for passage in cut(blocks):
        given = passage.heading, passage.page, passage.text, passage.marks
        for found in re.finditer(r"day \d+|row \d+ \d+|\d+\. Part", passage.text):
            heading, page = where(*given, found.start())
            assert page == true[found[0]][1]
            if not found[0].endswith("Part"):
                # "1. Part › 2. Part", and for the rest of a large table also its own name
                last = heading.partition(" › Table ")[0].partition("Table ")[0].split(" › ")[-1]
                assert last == true[found[0]][0]


def test_a_passage_says_where_it_stands():
    blocks = [
        Block("heading", "Lease", level=1),
        Block("heading", "3. Rent", level=2),
        Block("text", text(6)),
        Block("heading", "3.1 Interest", level=3),
        Block("text", text(6)),
        Block("heading", "4. Keys", level=2),
        Block("text", text(6)),
    ]
    headings = [passage.heading for passage in cut(blocks)]
    assert headings == ["Lease › 3. Rent", "Lease › 3. Rent › 3.1 Interest", "Lease › 4. Keys"]


def test_short_parts_share_a_passage():
    blocks = [Block("heading", "1. Rent", level=1), Block("text", text(1))]
    blocks += [Block("heading", "2. Keys", level=1), Block("text", text(1, first=7))]
    [passage] = cut(blocks)
    assert passage.heading == "1. Rent"
    second = passage.text.index("2. Keys")
    assert passage.marks == ((0, "heading", 1), (second, "heading", 1))
    given = passage.heading, passage.page, passage.text, passage.marks
    assert [where(*given, at)[0] for at in (0, 20, second - 1)] == ["1. Rent"] * 3
    assert [where(*given, at)[0] for at in (second, second + 20)] == ["2. Keys"] * 2


def test_two_headings_above_a_text_both_name_it():
    blocks = [Block("heading", "Lease", level=1), Block("heading", "3. Rent", level=2)]
    [passage] = cut([*blocks, Block("text", text(1))])
    given = passage.heading, passage.page, passage.text, passage.marks
    assert where(*given, passage.text.index("Whoever")) == ("Lease › 3. Rent", None)
    # Nothing but headings, as at the end of some documents: that's no reason to fail.
    [passage] = cut(blocks)
    given = passage.heading, passage.page, passage.text, passage.marks
    assert where(*given, 9)[0] == passage.heading


def test_a_heading_stays_with_its_text():
    long = "What becomes of the keys when the lease ends " * 3
    blocks = [
        Block("text", text(3)),
        Block("heading", long.strip(), level=1),
        Block("text", text(16)),
    ]
    assert len(text(3)) < LEAST < len(text(3) + long)
    [passage] = cut(blocks)
    assert passage.text.count("\n\n") == 2


def test_the_rest_of_a_large_table_still_knows_its_name():
    rows = "\n".join(f"day {n}\t{'x' * 50}" for n in range(200))
    table = Block("table", f"Table 2. What it costs\n{rows}", 5)
    first, *rest = cut([Block("heading", "Rent", 5, 1), table])
    assert first.heading == "Rent"
    assert {passage.heading for passage in rest} == {"Rent › Table 2. What it costs"}
    assert {passage.marks for passage in rest} == {((0, "on", 0), (0, "table", 0))}
    whole = Block("table", "\n".join(rows.split("\n")[:60]), 5)
    assert LEAST < AIM < len(whole.text) < TABLE
    assert [passage.text for passage in cut([whole])] == [whole.text]


def test_a_paragraph_that_was_cut_says_so():
    first, *rest = cut([Block("text", text(40))])
    assert first.marks == ()
    assert all(passage.marks == ((0, "on", 0),) for passage in rest)


@pytest.mark.parametrize(
    "words", ["नमस्ते दुनिया " * 700, "租金在每月的第三天到期" * 300, "word " * 1000]
)
def test_a_text_without_an_end_is_cut_somewhere(words):
    """No full stop for pages: it's cut between two words, and otherwise between two signs."""
    passages = list(cut([Block("text", words.strip())]))
    assert all(len(passage.text.encode()) <= AIM for passage in passages)
    assert "".join("".join(passage.text for passage in passages).split()) == "".join(words.split())
    if "word" in words:
        assert {word for passage in passages for word in passage.text.split()} == {"word"}


def test_the_end_of_a_sentence_in_other_scripts():
    [first, *_] = cut([Block("text", "किराया तीसरे दिन देय है। " * 60)])
    assert first.text.endswith("है।")
    [first, *_] = cut([Block("text", "租金在每月的第三天到期。" * 60)])
    assert first.text.endswith("到期。")


def test_signs_that_nobody_could_quote_are_gone():
    assert clean("The \ufb01rst\u00ad \x00rent\ud800\ue001: \uf0b7\u00a05") == "The first rent: • 5"
    assert clean("fu\u0308r") == "f\u00fcr"  # two signs that look like one


# ---------------------------------------------------------------- plain texts
def read(words):
    return [(block.kind, block.level, block.text) for block in plain.read(words.encode())]


def test_markdown():
    words = "# Lease\n## Rent ##\nDue on day 3.\n\n- in cash\n- in full\n\n"
    words += "| Month | Rent |\n|---|---|\n| May | 900 |"
    assert read(words) == [
        ("heading", 1, "Lease"),
        ("heading", 2, "Rent"),
        ("text", 0, "Due on day 3."),
        ("text", 0, "- in cash\n- in full"),
        ("text", 0, "| Month | Rent |\n|---|---|\n| May | 900 |"),
    ]


def test_titles_in_a_plain_text():
    assert read("LEASE\n\nChapter IX. Of keys\n\nIX\n\nThe rent.\n\nPart of it is due") == [
        ("heading", 1, "LEASE"),
        ("heading", 2, "Chapter IX. Of keys"),
        ("text", 0, "IX"),
        ("text", 0, "The rent."),
        ("text", 0, "Part of it is due"),
    ]


def test_lines_that_only_end_because_the_page_was_full():
    long = "Whoever pays the rent later than on the third day\r\nowes interest on it."
    assert read(long) == [("text", 0, long.replace("\r\n", " "))]
    address = "Mary Miller\n12 Long Road\nBengaluru"
    assert read(address) == [("text", 0, address)]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_the_letters_of_other_programs(encoding):
    assert [block.text for block in plain.read("Größe – 5 €".encode(encoding))] == ["Größe – 5 €"]
