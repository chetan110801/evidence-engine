"""The measure of the reader: a paper made up on the spot, as a PDF and as a structured text."""

import asyncio
import json
import sys

import httpx2
import pytest

from evals import reading
from tests.files import BOLD, Put, a_pdf

RENT = "The rent is due on the third day of each month."
KEYS = "The keys belong to the landlord, and so do the doors of the house."
PAPER = f"""<article><front><article-title>A lease</article-title></front><body>
<sec><label>1</label><title>Rent &amp; interest</title><p>{RENT} Too short. See <xref>4</xref>.</p>
  <sec><title>Keys</title><p>{KEYS.replace("doors", "<italic>doors</italic>")}</p>
  <p>Twice <inline-formula>x</inline-formula> the rent of the first month is due.</p></sec></sec>
<table-wrap><label>Table 1</label><table><tr><th>Month</th><th>Rent</th></tr>
<tr><td>May</td><td>900.5</td></tr><tr><td/><td>12</td></tr></table>
<p>A note that belongs to the table and to no paragraph.</p></table-wrap>
</body></article>""".encode()


def test_the_key_of_a_paper():
    right = reading.key(PAPER)
    assert right.headings == ["Rent & interest", "Keys"]
    assert right.sentences == [RENT, KEYS]  # nothing with a formula, nothing from the table
    assert right.cells == ["Month", "Rent", "May", "900.5", "12"]
    assert {"alease", "table1", "abstract"} <= right.also
    with pytest.raises(ValueError, match="without its text"):
        reading.key(b"<article><front/></article>")


def test_what_counts():
    right = reading.key(PAPER)
    good = [("heading", "1. Rent & Interest"), ("text", f"{RENT} Too short. See 4.")]
    good += [("heading", "KEYS"), ("text", KEYS), ("table", "Month\tRent\nMay\t900.5\n\t12")]
    everything = {"sentences": 2, "in one paragraph": 2, "somewhere": 2, "headings": 2}
    everything |= {"found": 2, "ours": 2, "ours, but none": 0, "cells": 5, "cells somewhere": 5}
    assert reading.compare(good, right) == everything | {"cells in a table": 5}
    # A sentence in two pieces, a heading in a paragraph, a label as a heading, no table.
    half = len(KEYS) // 2
    bad = [("text", f"1. Rent & Interest {RENT}"), ("text", KEYS[:half]), ("text", KEYS[half:])]
    bad += [("heading", "Mary said so"), ("text", "Month Rent May 900.5")]
    assert reading.compare(bad, right) == everything | {
        "in one paragraph": 1,
        "found": 0,
        "ours": 1,
        "ours, but none": 1,
        "cells somewhere": 4,
        "cells in a table": 0,
    }


def test_from_the_files_to_the_numbers(tmp_path, monkeypatch, capsys):
    lines = [Put("Rent & interest", 72, 740, 14, BOLD), Put(RENT, 72, 720)]
    lines += [Put("Keys", 72, 690, 14, BOLD), Put(KEYS, 72, 670)]
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "A.pdf").write_bytes(a_pdf(lines))
    (tmp_path / "data" / "A.xml").write_bytes(PAPER)
    monkeypatch.setattr(reading, "FOLDER", tmp_path / "data")
    monkeypatch.setattr(reading, "RUNS", tmp_path)
    monkeypatch.setattr(reading, "MADE_WITH", ["A"])  # it's there, so nothing is downloaded
    monkeypatch.setattr(sys, "argv", ["reading"])
    reading.main()
    said = capsys.readouterr().out
    assert "1 papers, 1 pages" in said
    assert "sentences, whole and in one paragraph   100.0% of 2 (worst: 100%)" in said
    assert "headings that we found                  100.0% of 2" in said
    assert "cells of tables, in one of our tables     0.0% of 5" in said
    kept = json.loads((tmp_path / "reading" / "made_with.json").read_text())
    assert (kept["A"]["pages"], kept["A"]["found"]) == (1, 2)


def test_an_exam_draws_papers_from_journals_that_we_dont_know(tmp_path, monkeypatch):
    """The library is a stand-in. Every fourth of its papers may be used, and they come from five
    journals."""
    good = {"license_code": "CC BY", "pdf_url": "s3://x"}

    def answer(request):
        name, _, kind = str(request.url).rpartition("/")[2].rpartition(".")
        number = int(name[3:-2])
        about = {
            "KNOWN": good | {"citation": "Law of the House. 2020 May 1;2(1):3"},
            0: good | {"citation": f"Journal {number // 4 % 5}. 2021;1(2):3"},
            1: good | {"citation": "Closed. 2021", "license_code": "TDM"},
            2: good | {"citation": "Scanned. 1921", "is_historical_ocr": True},
            3: good | {"citation": "Law of the House. 2022 Jan 1;4(1):3"},
        }["KNOWN" if name == "PMC1.1" else number % 4]
        if kind == "json":
            return httpx2.Response(404 if number % 7 == 0 else 200, json=about)
        return httpx2.Response(200, content=PAPER if kind == "xml" else b"%PDF")

    async def draw(many):
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(answer)) as client:
            return await reading.Library(client).draw(many)

    monkeypatch.setattr(reading, "FOLDER", tmp_path)
    monkeypatch.setattr(reading, "MADE_WITH", ["PMC1.1"])
    names = asyncio.run(draw(5))
    assert len({int(name[3:-2]) // 4 % 5 for name in names}) == len(names) == 5
    assert all(int(name[3:-2]) % 4 == 0 for name in names)
    assert sorted(file.stem for file in tmp_path.glob("*.xml")) == names
    assert len(asyncio.run(draw(2))) == 2
    assert len(list(tmp_path.glob("*.pdf"))) <= 7  # it downloads no more than it needs
