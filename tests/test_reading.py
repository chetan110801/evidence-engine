"""A file goes in, passages come out: through the real process, with its limits."""

import asyncio
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from evidence_engine.documents import reading
from evidence_engine.documents.reading import __main__ as child
from evidence_engine.documents.reading.blocks import CantReadError
from evidence_engine.documents.reading.kinds import kind_of
from tests.files import a_locked_pdf, a_pdf, a_word_file, page, paragraph

RENT = "The rent is due on the third day of each month. Whoever pays later owes interest on it."


def read(file, most_pages=1000, **limits):
    return asyncio.run(reading.read(file, most_pages, **limits))


def text(got):
    return "\n\n".join(passage["text"] for passage in got.passages)


def test_a_pdf_a_word_file_and_a_text_say_the_same():
    pdf = read(a_pdf(page("# Payment", RENT)))
    word = read(a_word_file(paragraph("Payment", bold=True), paragraph(RENT)))
    plain = read(f"# Payment\n\n{RENT}\n".encode())
    for got in (pdf, word, plain):
        assert text(got) == f"Payment\n\n{RENT}"
        assert got.passages[0]["heading"] == "Payment"
        assert got.pages == 1
    assert [got.passages[0]["page"] for got in (pdf, word, plain)] == [1, None, None]


def test_a_pdf_that_somebody_wrote_by_hand():
    """It has no list of its parts, like some that got damaged on their way. CI also gives it to the
    reader inside the container."""
    file = (Path(__file__).parent / "keys.pdf").read_bytes()
    assert text(read(file)) == "The keys belong to the landlord."


def test_pages_that_are_pictures_are_counted():
    got = read(a_pdf(page(RENT), pictures=3))
    assert (got.pages, got.pictures) == (4, 3)


@pytest.mark.parametrize(
    ("file", "word"),
    [
        (a_pdf(pictures=2), "no_text"),  # a scan
        (b"", "no_text"),
        (b" \n\n ", "no_text"),
        (a_locked_pdf(), "locked"),
        (b"%PDF-1.7 and then nothing that makes sense", "damaged"),
        (a_word_file(paragraph(RENT))[:-50], "damaged"),
        (b"PK\x03\x04 word/document.xml and then nothing", "damaged"),
        (a_word_file("<w:p>"), "damaged"),
        (a_pdf(*[page(RENT)] * 4), "too_many_pages"),
        (RENT.encode() * 200, "too_many_pages"),
        (b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 9, "wrong_kind"),
    ],
)
def test_a_file_that_we_cant_read_gets_one_word(file, word):
    with pytest.raises(CantReadError, match=rf"^{word}$"):
        child.answer(file, most_pages=3)


def test_the_word_comes_out_of_the_process():
    with pytest.raises(reading.NotReadError, match=r"^locked$"):
        read(a_locked_pdf())


@pytest.mark.parametrize(
    ("file", "kind"),
    [
        (a_pdf(page(RENT)), "pdf"),
        (b"\n\n%PDF-1.4", "pdf"),
        (a_word_file(paragraph(RENT)), "word"),
        (b"PK\x03\x04 xl/workbook.xml", None),
        ("Größe, नमस्ते".encode(), "text"),
        ("naïve".encode("cp1252"), "text"),
        ("Größe".encode("utf-16"), "text"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 an old Word file", None),
        (b"{\\rtf1 rich text}", None),
        (b"<!DOCTYPE html><title>Not found</title>", None),
        (b'<?xml version="1.0"?>\n<html xmlns="x">', None),
        (b"half a text \x00\x01\x02", None),
    ],
)
def test_the_kind_of_a_file_comes_from_its_bytes(file, kind):
    assert kind_of(file) == kind


@pytest.fixture
def another_reader(monkeypatch):
    """Some other code runs in the place of our reader, with the same pipes."""
    started = []
    real = asyncio.create_subprocess_exec

    def put(code):
        async def instead(program, *_, **pipes):
            started.append(await real(program, "-c", code, **pipes))
            return started[-1]

        monkeypatch.setattr(asyncio, "create_subprocess_exec", instead)
        return started

    return put


def test_a_file_that_takes_too_long_ends_its_process_and_nothing_else(another_reader):
    started = another_reader("import time, sys; sys.stdin.buffer.read(); time.sleep(60)")
    with pytest.raises(reading.NotReadError, match="too_hard"):
        read(b"a file", seconds=0.3)
    assert started[0].returncode == -9
    with pytest.raises(ProcessLookupError):
        os.kill(started[0].pid, 0)


def test_a_process_that_says_too_much_is_stopped(another_reader, monkeypatch):
    another_reader("print('x' * 3_000_000)")
    monkeypatch.setattr(reading, "MOST_OUTPUT", 1_000_000)
    with pytest.raises(reading.NotReadError, match="too_hard"):
        read(b"a file")


@pytest.mark.parametrize("code", ["import os; os.abort()", "print('{}'); raise SystemExit(3)", ""])
def test_a_process_that_ends_without_an_answer(another_reader, code):
    """As if the file had crashed it, or as if it had run out of time or memory."""
    another_reader(code)
    with pytest.raises(reading.NotReadError, match="too_hard"):
        read(b"a file" * 100_000)


def test_a_bug_in_the_process_is_ours_and_not_the_files(another_reader):
    another_reader('print(\'{"bug": "KeyError in _joined, line 7"}\')')
    with pytest.raises(reading.ReaderBrokenError, match="KeyError in _joined, line 7"):
        read(b"a file")


def in_the_child(code, file=b""):
    """Some code in a process with the same limits. What it prints comes back."""
    begin = "from evidence_engine.documents.reading.__main__ import limit; limit()\n"
    return subprocess.run(
        [sys.executable, "-I", "-c", begin + code], input=file, capture_output=True
    )


def test_the_process_can_do_little(tmp_path):
    many = in_the_child("x = bytearray(600_000_000)")
    assert b"MemoryError" in many.stderr
    write = in_the_child(f"open({str(tmp_path / 'x')!r}, 'w').write('x')")
    assert b"File too large" in write.stderr
    start = in_the_child("import subprocess; subprocess.run(['true'])")
    assert b"BlockingIOError" in start.stderr or b"PermissionError" in start.stderr
    more = in_the_child("import resource as r; r.setrlimit(r.RLIMIT_AS, (9**12, 9**12))")
    assert b"ValueError" in more.stderr


def test_the_process_knows_none_of_our_keys(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "a key")
    seen = {}
    real = asyncio.create_subprocess_exec

    async def watched(*command, **more):
        seen.update(more, command=command)
        return await real(*command, **more)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", watched)
    read(RENT.encode())
    assert seen["env"] == {}
    assert "-I" in seen["command"]


def test_a_bug_of_ours_says_where_and_not_what_stands_in_the_file(monkeypatch, capsys):
    def broken(*_):
        raise ValueError("The rent is due")

    monkeypatch.setattr(child, "limit", lambda: None)
    monkeypatch.setattr(child, "cut", broken)
    monkeypatch.setattr(sys, "argv", ["reading", "10"])
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(RENT.encode())))
    child.main()
    said = json.loads(capsys.readouterr().out)
    assert list(said) == ["bug"]
    assert said["bug"].startswith("ValueError in broken, line ")
