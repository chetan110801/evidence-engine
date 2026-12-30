"""The process that reads one file. The file comes in at the standard input, and one line of JSON
goes out: its passages, or a word that says why there are none."""

import json
import math
import os
import resource
import sys
import traceback
from dataclasses import asdict

from evidence_engine.documents.reading import layout, pdf, plain, word
from evidence_engine.documents.reading.blocks import Block, CantReadError
from evidence_engine.documents.reading.cut import cut
from evidence_engine.documents.reading.kinds import kind_of

MEMORY = 512_000_000  # bytes. The largest files that we tried took a third of it
SECONDS = 170  # of computing
PAGE = 3000  # signs. A text without pages is counted as if it had some
LEAST = 20  # signs. A file with fewer has no text


def limit() -> None:
    """Before it looks at the file. Nobody can raise these again, not even this process."""
    for what, most in [
        (resource.RLIMIT_AS, MEMORY),
        (resource.RLIMIT_CPU, SECONDS),
        (resource.RLIMIT_FSIZE, 0),  # it can write no file
        (resource.RLIMIT_NPROC, 0),  # and start no program
        (resource.RLIMIT_CORE, 0),  # and what it had in its memory is never saved
    ]:
        resource.setrlimit(what, (most, most))
    os.nice(10)  # whoever asks a question at the same time goes first


def answer(file: bytes, most_pages: int) -> dict[str, object]:
    pages, pictures, blocks = _read(file, most_pages)
    signs = sum(len(block.text) for block in blocks)
    if signs < LEAST:
        raise CantReadError("no_text")
    pages = pages or math.ceil(signs / PAGE)
    if pages > most_pages or signs > 4 * PAGE * most_pages:
        raise CantReadError("too_many_pages")
    passages = [asdict(passage) for passage in cut(blocks)]
    return {"pages": pages, "pictures": pictures, "passages": passages}


def _read(file: bytes, most_pages: int) -> tuple[int, int, list[Block]]:
    """Its pages, how many of them are pictures, and its text."""
    match kind_of(file):
        case "pdf":
            found = pdf.read(file, most_pages)
            return found.many, found.pictures, list(layout.blocks(found.lines))
        case "word":
            return 0, 0, word.read(file)
        case "text":
            return 0, 0, plain.read(file)
        case None:
            raise CantReadError("wrong_kind")


def main() -> None:
    limit()
    try:
        said = answer(sys.stdin.buffer.read(), int(sys.argv[1]))
    except CantReadError as error:
        said = {"problem": str(error)}
    except MemoryError:
        said = {"problem": "too_hard"}
    except Exception as error:
        # Where it happened, and not what the error says: that could be words of the file.
        last = traceback.extract_tb(error.__traceback__)[-1]
        said = {"bug": f"{type(error).__name__} in {last.name}, line {last.lineno}"}
    sys.stdout.write(json.dumps(said))


if __name__ == "__main__":
    main()
