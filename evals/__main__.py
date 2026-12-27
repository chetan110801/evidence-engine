"""Run the cases.

    python -m evals --all --replay            saved answers only: tests our code, costs nothing
    python -m evals --case power-posing       asks the judge step again: compares prompts, models.
                                              Several names work, too
    python -m evals --all --live              everything new: also measures the search
      --times 3   each case three times: a model doesn't give the same answer every time
      --save      keep what was answered as the new saved answers, also for the page's examples
      --review    a second model judges every sentence (judges/model.py)
      --folder x  leave the records in evals/runs/x instead of a new folder with a number

Prints one line for each run, `pass NAME` or `FAIL NAME`, and leaves its record in evals/runs/.
Exit code 0: all passed, 1: at least one failed, 2: a case couldn't be run. Then its saved answers
belong to another request, or a service gave no answer: that says nothing about our code.
Two runs are compared with evals/compare.py.
"""

import argparse
import asyncio
import json
import sys
import traceback
from collections import defaultdict
from typing import Any

import httpx2

from evals import cases, examples
from evals.judges import model as model_judge
from evals.judges import rules
from evidence_engine import prompts
from evidence_engine.monitor import share, summary
from evidence_engine.pipeline import DEADLINE, answer
from evidence_engine.records import Run
from evidence_engine.services.interface import Services
from evidence_engine.services.live import LiveServices
from evidence_engine.services.saved import (
    ALL_STEPS,
    ChangedRequestError,
    SavedServices,
    fingerprint,
)
from evidence_engine.settings import get_settings

AT_ONCE = 5


async def run_case(case: cases.Case, services: SavedServices) -> tuple[Run, dict[str, Any]]:
    """Run the case and let the rules judge it. The record is what a person or an agent reads."""
    settings = get_settings()
    run = Run(text=case.text, release=settings.release, model=settings.model)
    crash = None
    try:
        async for _ in answer(run, services):
            pass
    except ChangedRequestError:
        raise
    except Exception:  # a crash is a failed case, and the record says where
        crash = traceback.format_exc()

    works = [w for e in services.exchanges if e.step == "search" for w in e.answer["results"]]
    broken = rules.broken(run, works)
    record = {"case": case.id, "expected": case.expected, **run.model_dump(mode="json")}
    as_expected = all(record.get(field) == value for field, value in case.expected.items())
    found = {p.id for p in run.given} | {p.doi for p in run.given}
    record |= {
        "passed": as_expected and not broken and crash is None,
        "rules_broken": broken,
        "key_paper_read": bool(found & set(case.key_papers)) if case.key_papers else None,
        "crash": crash,
    }
    return run, record


def no_answer(run: Run, services: SavedServices) -> str | None:
    """Which service gave none, and why. An answer that we couldn't use is no such case: its
    cause can be our prompt or our form."""
    last = run.steps[-1]
    if run.problem is None or last.name in {e.step for e in services.exchanges}:
        return None
    return f"no answer for the step {last.name!r} ({last.problem})"


def scores(records: list[dict[str, Any]], runs: list[Run]) -> dict[str, Any]:
    """The numbers of one test run, next to the requirements they belong to."""
    each: dict[str, list[bool]] = defaultdict(list)
    for r in records:
        each[r["case"]].append(r["passed"])
    # The two mistakes don't cost the same: a false label misleads, saying too little doesn't.
    labels = [(r["label"], r["expected"]["label"]) for r in records if r["expected"].get("label")]
    nothing = [r for r in records if r["expected"].get("label") == "Not enough evidence"]
    with_key = [r for r in records if r["key_paper_read"] is not None]
    reviews = [v["follows"] for r in records for v in r.get("reviews", [])]
    return {
        "cases": len(each),
        "passed every time": sum(all(runs) for runs in each.values()),
        "passed sometimes": sorted(case for case, runs in each.items() if any(runs) != all(runs)),
        "rules broken (must be 0)": sum(len(r["rules_broken"]) for r in records),
        "a false label": sum(
            got not in (right, "Not enough evidence", None) for got, right in labels
        ),
        "said less than the papers": sum(
            got == "Not enough evidence" != right for got, right in labels
        ),
        "R2 says so when papers don't answer": share(
            sum(r["passed"] for r in nothing), len(nothing)
        ),
        "R3 key paper read": share(sum(r["key_paper_read"] for r in with_key), len(with_key)),
        "sentence follows from its quotes": share(reviews.count("yes"), len(reviews)),
        **summary(runs),
    }


def made_with() -> dict[str, str]:
    """What a score belongs to. The prompts have a fingerprint, also before they're committed."""
    settings = get_settings()
    texts = {name: prompts.load(name) for name in ("query", "judge")}
    return {"model": settings.model, "release": settings.release, "prompts": fingerprint(texts)}


async def main(options: argparse.Namespace) -> int:
    if not options.replay and get_settings().openrouter_api_key is None:
        print("OPENROUTER_API_KEY isn't set: only --replay works", file=sys.stderr)
        return 2
    ids = cases.all_ids() if options.all else options.case
    folder = cases.folder_for(options.folder or ("replay" if options.replay else None))
    ask_again = ALL_STEPS if options.live else frozenset({"judge"})
    side_by_side = asyncio.Semaphore(AT_ONCE)
    runs, records, stuck = [], [], 0

    async def one(case_id: str, n: int, live: Services) -> None:
        nonlocal stuck
        async with side_by_side:
            services = SavedServices(
                cases.load_saved(case_id), None if options.replay else live, ask_again
            )
            try:
                run, record = await run_case(cases.load(case_id), services)
                runs.append(run)  # a service that is down belongs into the numbers, too
                why = no_answer(run, services)
            except (FileNotFoundError, ChangedRequestError) as error:
                why = str(error)
            if why:
                print(f"can't run {case_id}: {why}", file=sys.stderr)
                stuck += 1
                return
            if options.review:
                record["reviews"] = await model_judge.review_all(run, live)
        text = json.dumps(record, indent=2, ensure_ascii=False)
        name = case_id if n == 1 else f"{case_id}-{n}"
        (folder / f"{name}.json").write_text(text + "\n", encoding="utf-8")
        if options.save:
            cases.save(case_id, services.exchanges)
            if case_id in examples.CASES:
                await examples.write(case_id)
        records.append(record)
        # At once: whoever stops this program after a while has the lines until then.
        print(f"{'pass' if record['passed'] else 'FAIL'} {case_id}", flush=True)

    async with httpx2.AsyncClient(timeout=DEADLINE) as client, asyncio.TaskGroup() as group:
        live = LiveServices(client, get_settings())
        for n in range(1, options.times + 1):
            for case_id in ids:
                group.create_task(one(case_id, n, live))

    if not options.replay:
        text = json.dumps(made_with() | scores(records, runs), indent=2, ensure_ascii=False)
        (folder / "summary.json").write_text(text + "\n", encoding="utf-8")
        print(text)
    return 2 if stuck else int(not all(r["passed"] for r in records))


def read_options(words: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evals")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--case", nargs="+", metavar="NAME")
    which.add_argument("--all", action="store_true")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--replay", action="store_true", help="saved answers only")
    how.add_argument("--live", action="store_true", help="ask for everything again")
    parser.add_argument("--times", type=int, default=1, help="run each case so many times")
    parser.add_argument("--save", action="store_true", help="keep the answers of this run")
    parser.add_argument("--folder", metavar="NAME", help="for the records, in evals/runs/")
    parser.add_argument("--review", action="store_true", help="a second model judges sentences")
    options = parser.parse_args(words)
    if options.save and options.times > 1:
        parser.error("--save keeps one answer for each case, so it doesn't go with --times")
    return options


if __name__ == "__main__":
    sys.exit(asyncio.run(main(read_options(sys.argv[1:]))))
