"""A file becomes passages, in a process of its own.

A file is a text from a stranger, and it can attack the program that reads it. So the rest of this
folder runs in a process that has no keys, may write nothing and start nothing, and ends when it
takes too much time or memory (__main__.py). Whatever happens in there, the app goes on.

    kinds.py     which kind of file it is
    blocks.py    what a text is made of: headings, paragraphs, tables
    pdf.py       a PDF, letter by letter: which line stands where
    layout.py    from lines to blocks
    word.py      a Word file
    plain.py     a plain text or a Markdown file
    cut.py       from blocks to passages

Nothing in this folder knows of accounts, of the database or of the network.
"""

import asyncio
import json
import sys
from dataclasses import dataclass
from typing import Any, cast

MOST_SECONDS = 180.0  # to read one file. A book of 300 pages takes a few
MOST_OUTPUT = 40_000_000  # bytes. The text of 1,000 full pages is a tenth of it


@dataclass(frozen=True)
class Read:
    """What came out of a file."""

    pages: int
    pictures: int  # so many of its pages have no text, only pictures: nobody can ask about them
    passages: list[dict[str, Any]]  # cut.Passage, as JSON


class NotReadError(Exception):
    """The file is at fault. One word says how, and the page has the sentence for it."""


class ReaderBrokenError(Exception):
    """We are at fault. It says where in our code, and nothing of what stands in the file."""


async def read(file: bytes, most_pages: int, seconds: float = MOST_SECONDS) -> Read:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",  # it takes no code from the folder it starts in
        "-m",
        "evidence_engine.documents.reading",
        str(most_pages),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={},  # our keys stand in ours
    )
    try:
        async with asyncio.timeout(seconds):
            _, answer = await asyncio.gather(
                _given(cast(asyncio.StreamWriter, process.stdin), file),
                _taken(cast(asyncio.StreamReader, process.stdout)),
            )
            await process.wait()
    except TimeoutError:
        raise NotReadError("too_hard") from None
    finally:
        if process.returncode is None:
            process.kill()
        await process.communicate()  # it closes both pipes, also if something is still in them
    if process.returncode != 0 or not answer:
        raise NotReadError("too_hard")  # it ran out of memory or time, or the file crashed it
    said = json.loads(answer)
    if "bug" in said:
        raise ReaderBrokenError(said["bug"])
    if "problem" in said:
        raise NotReadError(said["problem"])
    return Read(said["pages"], said["pictures"], said["passages"])


async def _given(pipe: asyncio.StreamWriter, file: bytes) -> None:
    try:
        pipe.write(file)
        await pipe.drain()
        pipe.close()
    except ConnectionError:
        pass  # it has ended already. Its exit code says why


async def _taken(pipe: asyncio.StreamReader) -> bytes:
    parts, size = [], 0
    while part := await pipe.read(1 << 16):
        size += len(part)
        if size > MOST_OUTPUT:
            raise TimeoutError
        parts.append(part)
    return b"".join(parts)
