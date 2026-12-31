"""How well do we read a PDF? Papers can say it, because each exists twice: as a PDF, and as a
structured text that marks every heading, every sentence and every cell of a table.

    python -m evals.reading           the 90 papers that our rules were made with
    python -m evals.reading --exam    30 new ones, drawn by chance. Our rules have never seen them

They come from PubMed Central, each from another journal, and anybody may use them (CC BY). They
are downloaded once, to data/raw/reading/, and never committed. What comes out is kept in
evals/runs/reading/, in numbers only. No model is asked, so it costs nothing.
https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/

An exam is only worth something once. Whoever looks at what went wrong in it, and then changes a
rule, adds its papers to MADE_WITH. The next exam draws others.

Only letters and digits are compared. How a print sets blanks, hyphens and dashes doesn't count.
"""

import argparse
import asyncio
import json
import random
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import httpx2

from evals.cases import RUNS
from evidence_engine.documents.reading import layout, pdf

FOLDER = Path(__file__).parents[1] / "data" / "raw" / "reading"
SOURCE = "https://pmc-oa-opendata.s3.amazonaws.com/{0}/{0}"
MADE_WITH = """
PMC10002206.1 PMC10214113.1 PMC10218660.1 PMC10523622.1 PMC10543826.1 PMC10572489.1 PMC10651117.1
PMC10688439.1 PMC10755152.1 PMC10763071.1 PMC11011774.1 PMC11079370.1 PMC11182530.1 PMC11212646.1
PMC11214228.1 PMC11247885.1 PMC11273946.1 PMC11325999.1 PMC11366674.1 PMC11390820.1 PMC11522864.1
PMC11587028.1 PMC11594921.1 PMC11853449.1 PMC11885953.1 PMC11890025.1 PMC11896917.1 PMC12180382.1
PMC12281045.1 PMC12287700.1 PMC12394244.1 PMC12429887.1 PMC12485966.1 PMC12596484.1 PMC12605289.1
PMC12607352.1 PMC12665190.1 PMC12699258.1 PMC4072016.1 PMC4286219.1 PMC4333816.1 PMC4380923.1
PMC4716156.1 PMC4899922.1 PMC5048089.1 PMC5090650.1 PMC5179540.1 PMC5322545.1 PMC5371835.1
PMC5371964.1 PMC5455284.1 PMC5474850.1 PMC5727622.1 PMC5780468.1 PMC6091764.1 PMC6174020.1
PMC6199776.1 PMC6476986.1 PMC6528559.1 PMC6759590.1 PMC6934562.1 PMC7012798.1 PMC7113220.1
PMC7221594.1 PMC7295569.1 PMC7465914.1 PMC7551046.1 PMC7590936.1 PMC7673402.1 PMC7791828.1
PMC7903918.1 PMC8087281.1 PMC8089371.1 PMC8154867.1 PMC8185144.1 PMC8473052.1 PMC8522110.1
PMC8629867.1 PMC8743783.1 PMC8862624.1 PMC9014563.1 PMC9143620.1 PMC9339233.1 PMC9370745.1
PMC9524449.1 PMC9558561.1 PMC9587589.1 PMC9816228.1 PMC9975750.1 PMC9983213.1
""".split()

# What stands apart from the text that goes from paragraph to paragraph
APART: set[str] = set(
    "table-wrap table-wrap-group fig fig-group disp-formula supplementary-material boxed-text "
    "def-list disp-quote".split()
)
FORMULA: set[str] = set("inline-formula disp-formula tex-math math inline-graphic graphic".split())
FORMULA.add("{http://www.w3.org/1998/Math/MathML}math")
GAP = "\0"  # here stands something that no text can show
# Headings in print that the structured text knows as something else
PRINTED: set[str] = set(
    "abstract keywords references funding acknowledgments acknowledgements authorcontributions "
    "conflictofinterest conflictsofinterest competinginterests additionalinformation "
    "supplementarydata supportinginformation correspondence citation copyright orcid".split()
)

type Numbers = dict[str, int]


# ---------------------------------------------------------------- the key
@dataclass(frozen=True)
class Key:
    headings: list[str]
    sentences: list[str]
    cells: list[str]
    also: set[str]  # what else may stand on a line of its own, such as labels and bold words


def flat(text: str) -> str:
    signs = unicodedata.normalize("NFKC", text).lower()
    return "".join(sign for sign in signs if sign.isalnum())


def _inside(node: ET.Element, apart: set[str] = APART) -> str:
    def words(part: ET.Element) -> str:
        if part.tag in FORMULA | apart:
            return GAP + (part.tail or "")
        return (part.text or "") + "".join(map(words, part)) + (part.tail or "")

    return " ".join(((node.text or "") + "".join(map(words, node))).split())


def _outside(node: ET.Element, apart: set[str]) -> Iterator[ET.Element]:
    """Everything below it, but nothing below one of these."""
    for child in node:
        yield child
        if child.tag not in apart:
            yield from _outside(child, apart)


def key(paper: bytes) -> Key:
    root = ET.fromstring(paper)  # noqa: S314 - from a library, and it never gets near the app
    body = root.find(".//body")
    if body is None:
        raise ValueError("a paper without its text")
    headings, sentences = [], []
    for node in _outside(body, APART):
        if node.tag == "sec" and (title := node.find("title")) is not None and _inside(title):
            headings.append(_inside(title))
    for node in _outside(body, APART | {"p"}):
        if node.tag == "p":
            for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[])", _inside(node)):
                if GAP not in sentence and len(sentence.split()) >= 6:
                    sentences.append(sentence)
    cells = [
        _inside(cell)
        for table in body.iter("table-wrap")
        for row in table.iter("tr")
        for cell in row
        if cell.tag in ("td", "th")
    ]
    also = set(PRINTED)
    for tag in "title article-title label subject bold journal-title kwd named-content p".split():
        texts = (flat(_inside(node, set())) for node in root.iter(tag))
        also |= {_bare(text) for text in texts if text and (tag != "p" or len(text) <= 200)}
    return Key(headings, sentences, [cell for cell in cells if flat(cell)], also)


def _bare(heading: str) -> str:
    """Without its number: some papers have it in the print only."""
    return re.sub(r"^[\divx]+", "", heading)


# ---------------------------------------------------------------- how much of it we have
def compare(ours: Sequence[tuple[str, str]], right: Key) -> Numbers:
    """`ours`: the kind and the text of each block, in the order in which we read them."""
    blocks = [(kind, flat(text)) for kind, text in ours]
    everything = "".join(text for _, text in blocks)
    tables = "".join(text for kind, text in blocks if kind == "table")
    headings = [_bare(text) for kind, text in blocks if kind == "heading"]
    sentences, cells = [flat(s) for s in right.sentences], [flat(c) for c in right.cells]
    return {
        "sentences": len(sentences),
        "in one paragraph": sum(any(s in text for _, text in blocks) for s in sentences),
        "somewhere": sum(s in everything for s in sentences),
        "headings": len(right.headings),
        "found": sum(_bare(flat(heading)) in headings for heading in right.headings),
        "ours": len(headings),
        "ours, but none": sum(heading not in right.also for heading in headings),
        "cells": len(cells),
        "cells somewhere": sum(c in everything for c in cells),
        "cells in a table": sum(c in tables for c in cells),
    }


def one(name: str, folder: Path = FOLDER) -> Numbers:
    right = key((folder / f"{name}.xml").read_bytes())
    read = pdf.read((folder / f"{name}.pdf").read_bytes(), 1000)
    numbers = compare([(block.kind, block.text) for block in layout.blocks(read.lines)], right)
    return {"pages": read.many} | numbers


def summary(papers: dict[str, Numbers]) -> list[str]:
    all_ = Counter[str]()
    for numbers in papers.values():
        all_.update(numbers)

    def share(part: str, whole: str) -> str:
        """Of all papers together, and of the one that came out worst."""
        worst = min((n[part] / n[whole] for n in papers.values() if n[whole]), default=0)
        return f"{all_[part] / (all_[whole] or 1):6.1%} of {all_[whole]:,} (worst: {worst:.0%})"

    return [
        f"{len(papers)} papers, {all_['pages']:,} pages",
        f"sentences, whole and in one paragraph   {share('in one paragraph', 'sentences')}",
        f"sentences, anywhere in our text         {share('somewhere', 'sentences')}",
        f"headings that we found                  {share('found', 'headings')}",
        f"cells of tables, anywhere in our text   {share('cells somewhere', 'cells')}",
        f"cells of tables, in one of our tables   {share('cells in a table', 'cells')}",
        f"headings of ours that are none          {all_['ours, but none']} of {all_['ours']:,}",
    ]


# ---------------------------------------------------------------- where the papers come from
class Library:
    def __init__(self, client: httpx2.AsyncClient) -> None:
        self.client = client
        self.few = asyncio.Semaphore(12)

    async def get(self, name: str, kind: str) -> bytes | None:
        async with self.few:
            reply = await self.client.get(f"{SOURCE.format(name)}.{kind}")
        return reply.content if reply.status_code == 200 else None

    async def download(self, name: str) -> bool:
        """Whether it's there, in both forms. Only then it's kept."""
        files = {kind: FOLDER / f"{name}.{kind}" for kind in ("pdf", "xml")}
        if all(file.exists() for file in files.values()):
            return True
        both = {kind: await self.get(name, kind) for kind in files}
        if not both["pdf"] or b"<body" not in (both["xml"] or b""):
            return False
        for kind, content in both.items():
            files[kind].write_bytes(content or b"")
        return True

    async def draw(self, many: int) -> list[str]:
        """New papers, by chance, each from a journal that no other one comes from."""
        cards = await asyncio.gather(*[self.get(name, "json") for name in MADE_WITH])
        journals = {journal(json.loads(card)) for card in cards if card}
        names: list[str] = []
        while len(names) < many:
            numbers = random.SystemRandom().sample(range(4_000_000, 12_700_000), 60)
            tries = [f"PMC{number}.1" for number in numbers]
            cards = await asyncio.gather(*[self.get(name, "json") for name in tries])
            for name, card in zip(tries, cards, strict=True):
                about = json.loads(card) if card else {}
                if len(names) < many and may_be_used(about) and journal(about) not in journals:
                    journals.add(journal(about))
                    names += [name] if await self.download(name) else []
        return sorted(names)


def journal(about: dict[str, str]) -> str:
    """From "Nutrients. 2020 Oct 1;12(10):3037"."""
    return re.split(r"\.? \d{4}\b", about["citation"])[0]


def may_be_used(about: dict[str, str]) -> bool:
    free = about.get("license_code") in ("CC BY", "CC0") and bool(about.get("citation"))
    printed = not (about.get("is_historical_ocr") or about.get("is_manuscript"))
    return free and printed and bool(about.get("pdf_url"))


async def names_of(exam: int) -> list[str]:
    FOLDER.mkdir(parents=True, exist_ok=True)
    async with httpx2.AsyncClient(timeout=60) as client:
        library = Library(client)
        if exam:
            return await library.draw(exam)
        there = await asyncio.gather(*[library.download(name) for name in MADE_WITH])
        return [name for name, is_there in zip(MADE_WITH, there, strict=True) if is_there]


def main() -> None:
    asks = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    asks.add_argument("--exam", action="store_true", help="30 papers that our rules haven't seen")
    exam = asks.parse_args().exam
    names = asyncio.run(names_of(30 if exam else 0))
    with ProcessPoolExecutor(6) as pool:
        numbers = pool.map(partial(one, folder=FOLDER), names)
        papers: dict[str, Numbers] = dict(zip(names, numbers, strict=True))
    print("\n".join(summary(papers)))
    folder = RUNS / "reading"
    folder.mkdir(exist_ok=True)
    past = len(list(folder.glob("exam_*.json")))
    file = folder / (f"exam_{past + 1}.json" if exam else "made_with.json")
    file.write_text(json.dumps(papers, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
