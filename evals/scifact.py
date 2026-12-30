"""Can the model read a paper? The judge step alone, against labels by experts.

    python -m evals.scifact               the exam: 100 pairs, the same ones every time
    python -m evals.scifact --choose      150 other pairs, to choose between versions
      --model x           another model fills in the form
      --thinking low      it thinks before it writes

SciFact is a public set of claims, each with an abstract that supports it, contradicts it or
doesn't say. The experts also marked the sentences that decide, so we can see whether the model
quotes one of them. The data is downloaded to data/raw/ and never committed. Claims: CC BY 4.0.
Abstracts: ODC-By 1.0. https://github.com/allenai/scifact

Whoever tries seven versions and takes the best one has also taken the luckiest one. So versions
are compared on the 150 pairs, and only the winner sees the exam.
"""

import argparse
import asyncio
import io
import json
import random
import sys
import tarfile
import time
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Any, NamedTuple

import httpx2

from evals import experiments
from evals.cases import folder_for
from evidence_engine.monitor import share
from evidence_engine.pipeline import FOR_JUDGE
from evidence_engine.records import ReadPaper, Stance, Step
from evidence_engine.services.interface import Json, ServiceError, Services
from evidence_engine.services.live import LiveServices
from evidence_engine.settings import get_settings
from evidence_engine.steps.check import check
from evidence_engine.steps.judge import judge

SOURCE = "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz"
DATA = Path("data/raw/scifact")
STANCES: dict[str, Stance] = {"SUPPORT": "supports", "CONTRADICT": "contradicts"}
EXAM, CHOOSING = ("claims_dev.jsonl", 100), ("claims_train.jsonl", 150)  # no claim is in both


class Pair(NamedTuple):
    claim: str
    paper: ReadPaper
    right: Stance
    marked: tuple[str, ...]  # the sentences that decide, chosen by the experts


def download() -> None:
    answer = httpx2.get(SOURCE, timeout=60, follow_redirects=True).raise_for_status()
    DATA.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(answer.content)) as tar:
        for name in (EXAM[0], CHOOSING[0], "corpus.jsonl"):
            member = tar.extractfile(f"data/{name}")
            if member is None:
                raise FileNotFoundError(name)
            (DATA / name).write_bytes(member.read())


def choose(
    claims: Iterable[dict[str, Any]], corpus: Iterable[dict[str, Any]], many: int
) -> list[Pair]:
    """A third of each kind, drawn with a fixed seed. If all pairs were "supports", a model that
    always says "supports" would look perfect."""
    papers = {str(doc["doc_id"]): doc for doc in corpus}
    kinds: dict[Stance, list[Pair]] = {"supports": [], "contradicts": [], "doesnt_say": []}
    for claim in claims:
        for doc_id in map(str, claim["cited_doc_ids"]):
            evidence = claim["evidence"].get(doc_id)
            stance = STANCES[evidence[0]["label"]] if evidence else "doesnt_say"
            places = [n for part in evidence or () for n in part["sentences"]]
            marked = tuple(" ".join(papers[doc_id]["abstract"][n].split()) for n in places)
            kinds[stance].append(Pair(claim["claim"], _paper(papers[doc_id]), stance, marked))
    draw = random.Random(2026)  # noqa: S311 - the same pairs every time, on purpose
    pairs = [draw.sample(found, min(len(found), many // 3 + 1)) for found in kinds.values()]
    return [pair for of_all_kinds in zip(*pairs, strict=False) for pair in of_all_kinds][:many]


def _paper(doc: dict[str, Any]) -> ReadPaper:
    return ReadPaper(
        id=str(doc["doc_id"]), doi=None, title=doc["title"], year=None, journal=None,
        type="article", cited_by=0, retracted=False, abstract=" ".join(doc["abstract"]),
    )  # fmt: skip


class Version:
    """The app's own request, with a few fields changed: another model, or thinking."""

    def __init__(self, live: Services, changes: Json) -> None:
        self._live, self._changes = live, changes

    async def model(self, step: str, body: Json) -> Json:
        return await self._live.model(step, body | self._changes)

    async def search(self, params: dict[str, str]) -> Json:
        return await self._live.search(params)


async def read(pairs: list[Pair], services: Services, step: Step) -> list[dict[str, Any]]:
    """One row for each pair: what the experts say, what the model said, and what a visitor sees."""
    side_by_side = asyncio.Semaphore(10)

    async def one(pair: Pair) -> dict[str, Any]:
        said, shown, quote = "no answer", "doesnt_say", None
        async with side_by_side:
            asked, start = datetime.now(UTC), time.perf_counter()
            try:
                async with asyncio.timeout(FOR_JUDGE):
                    form = await judge(
                        pair.claim, "claim", (pair.paper,), get_settings().model, step, services
                    )
                said = form.papers[0].stance if form.papers else said
                for passed in check("claim", (pair.paper,), form.papers, []).judgements:
                    shown, quote = passed.stance, passed.quote
            except ServiceError, TimeoutError:
                pass
            seconds = time.perf_counter() - start
        return {
            "case": f"{pair.claim} | {pair.paper.id}",
            "right": pair.right,
            "said": said,
            "shown": shown,
            "quote": quote,
            "marked by the experts": any(m in quote or quote in m for m in pair.marked)
            if quote
            else None,
            "passed": said == pair.right,
            "time": asked.isoformat(timespec="milliseconds"),
            "seconds": round(seconds, 2),
        }

    return await asyncio.gather(*(one(pair) for pair in pairs))


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    table = Counter(f"{row['right']} -> {row['said']}" for row in rows)
    shown = [row for row in rows if row["shown"] != "doesnt_say"]
    good = [row for row in shown if row["shown"] == row["right"]]
    return {
        "pairs": len(rows),
        "R4 read correctly": share(sum(row["passed"] for row in rows), len(rows)),
        "right -> said": dict(sorted(table.items())),  # which mistakes, not only how many
        "after the check, a false side": len(shown) - len(good),  # the mistake that misleads
        "quotes that the experts marked too": share(
            sum(row["marked by the experts"] for row in good), len(good)
        ),
    }


async def main(options: argparse.Namespace) -> None:
    file, many = CHOOSING if options.choose else EXAM
    if not all((DATA / name).exists() for name in (file, "corpus.jsonl")):
        download()
    claims, corpus = (
        [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]
        for name in (file, "corpus.jsonl")
    )
    pairs = choose(claims, corpus, many)
    settings = get_settings()
    if settings.openrouter_api_key is None:
        kinds = dict(Counter(pair.right for pair in pairs))
        sys.exit(f"{len(pairs)} pairs are ready {kinds}, but OPENROUTER_API_KEY isn't set")
    model, step = options.model or settings.model, Step(name="judge")
    changes = {"model": model, "reasoning": {"effort": options.thinking}}
    async with httpx2.AsyncClient(timeout=FOR_JUDGE) as client:
        version = Version(LiveServices(client, settings), changes)
        rows = await read(pairs, version, step)
    seconds = [row["seconds"] for row in rows]
    numbers = {
        "day": datetime.now(UTC).date().isoformat(),
        "set": "choosing" if options.choose else "exam",
        "model": model,
        "thinking": options.thinking,
        **score(rows),
        "seconds": {
            "median": round(median(seconds), 1),
            "slowest": round(max(seconds), 1),
        },
        "tokens written for a pair": round(step.tokens_written / len(pairs)),
        "cost": round(step.cost, 4),
    }
    folder = folder_for()  # kept like every run, so that two can be compared
    for name, content in (("pairs", rows), ("summary", numbers)):
        text = json.dumps(content, indent=2, ensure_ascii=False)
        (folder / f"{name}.json").write_text(text + "\n", encoding="utf-8")
    print(json.dumps(numbers, indent=2))
    if settings.langsmith_api_key:
        experiments.send(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="evals.scifact")
    parser.add_argument("--choose", action="store_true", help="150 other pairs, not the exam")
    parser.add_argument("--model", help="another model than the app's")
    parser.add_argument("--thinking", choices=["none", "low", "medium", "high"], default="none")
    asyncio.run(main(parser.parse_args()))
