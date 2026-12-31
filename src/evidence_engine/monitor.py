"""Add up the records: how fast, how good, how expensive, and where it fails.

    python -m evidence_engine.monitor FILE...      lines of the log, or runs of the evals

The same numbers come from the live log, a test run and the load test, so they can be compared.
A wrong answer raises no error, so these numbers don't show it. Someone reads ten answers a week,
and before those every answer that a visitor has called wrong: they stand at the end.
"""

import json
import math
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from evidence_engine.records import Asked, Measured, Report, Run


def share(part: int, whole: int) -> float | None:
    """None when nothing was counted. A 0.0 there would read like the worst possible score: the
    live run of 30 December printed "sentence follows from its quotes: 0.0", and nobody had
    judged a single sentence."""
    return round(part / whole, 3) if whole else None


def percentile(values: Iterable[float], percent: int) -> float:
    """The value that `percent` of all values don't exceed. An average would hide slow requests."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(percent / 100 * len(ordered)) - 1)] if ordered else 0.0


def _done[Any_: Measured](runs: Sequence[Any_]) -> list[Any_]:
    return [r for r in runs if r.problem is None and not r.left]


def _took(runs: Sequence[Measured]) -> dict[str, Any]:
    """What can be said of every question, whatever it was about."""
    done = _done(runs)
    times: dict[str, list[float]] = {"all": [r.seconds for r in done]}
    for run in done:
        for step in run.steps:
            times.setdefault(step.name, []).append(step.seconds)
    return {
        "requests": len(runs),
        "problems": dict(Counter(r.problem for r in runs if r.problem)),
        "left before the answer": sum(r.left for r in runs),
        "seconds": {
            name: {"half": percentile(t, 50), "95 of 100": percentile(t, 95)}
            for name, t in times.items()
        },
        "cost": {
            "all": round(sum(r.cost for r in runs), 4),
            "one request": round(sum(r.cost for r in runs) / len(runs), 5) if runs else 0.0,
        },
    }


def summary(runs: Sequence[Run]) -> dict[str, Any]:
    done = _done(runs)
    quotes = sum(len(r.judgements) for r in done)
    lost = sum(d.what == "row" for r in done for d in r.dropped)
    return _took(runs) | {
        "labels": dict(Counter(r.label or "answered" for r in done)),
        "not enough evidence": share(
            sum(r.label == "Not enough evidence" for r in done), len(done)
        ),
        "quotes dropped": share(lost, quotes + lost),
        "papers nobody could read": sum(r.left_out.get("unreadable", 0) for r in runs),
        "query written by code": share(sum(r.query_by == "code" for r in done), len(done)),
    }


def own_summary(runs: Sequence[Asked]) -> dict[str, Any]:
    """The questions to somebody's own documents."""
    done = _done(runs)

    def added(step: str, what: str) -> int:
        return sum(r.out.get(step, {}).get(what) or 0 for r in done)

    why = Counter[str]()
    for run in done:
        why.update(run.out.get("check", {}).get("refused", {}))
    read = added("reorder", "passages")
    reordered = [r.out["reorder"] for r in done if "reorder" in r.out]
    return _took(runs) | {
        "the documents don't say": share(sum(not r.says for r in done), len(done)),
        "sentences refused": share(why.total(), added("answer", "sentences")),
        "refused because": dict(why.most_common()),
        # If one of the two searches brings nothing that the other one misses, it can go.
        "passages read, found by words": share(added("reorder", "by_words"), read),
        "passages read, found by meaning": share(added("reorder", "by_meaning"), read),
        "without the reranker": share(sum(r["best"] is None for r in reordered), len(reordered)),
    }


def called_wrong(runs: Iterable[Run], reports: Iterable[Report]) -> list[dict[str, Any]]:
    """The answers that visitors have called wrong, for a person to read. The most often called
    one comes first. Without a text, there is no such answer in this log: it's one of the page's
    saved answers, it's older, or somebody has made its number up."""
    said: dict[str, Counter[str]] = {}
    for report in reports:
        said.setdefault(report.request_id, Counter())[report.reason] += 1
    known = {run.request_id: run for run in runs}
    rows = []
    for number, reasons in sorted(said.items(), key=lambda item: -item[1].total()):
        run = known.get(number)
        rows.append(
            {
                "answer": number,
                "reasons": dict(reasons.most_common()),
                "text": run.text if run else None,
                "label": run.label if run else None,
            }
        )
    return rows


def read(text: str) -> list[Run]:
    found = (entry.get("run") or entry for entry in _entries(text))
    return [Run.model_validate(e) for e in found if "request_id" in e and "steps" in e]


def read_own(text: str) -> list[Asked]:
    return [Asked.model_validate(e["asked"]) for e in _entries(text) if "asked" in e]


def read_reports(text: str) -> list[Report]:
    return [Report.model_validate(e["report"]) for e in _entries(text) if "report" in e]


def _entries(text: str) -> list[dict[str, Any]]:
    """Lines of our log, or the list that Cloud Logging exports, or one saved run."""
    text = text.strip()
    lines = json.loads(text) if text.startswith("[") else [json.loads(x) for x in _parts(text)]
    return [line.get("jsonPayload") or line for line in lines]


def _parts(text: str) -> list[str]:
    try:
        json.loads(text)
    except ValueError:
        return [line for line in text.splitlines() if line.strip()]
    return [text]


def main() -> None:
    texts = [Path(name).read_text(encoding="utf-8") for name in sys.argv[1:]] or [sys.stdin.read()]
    runs = [run for text in texts for run in read(text)]
    reports = [report for text in texts for report in read_reports(text)]
    numbers = summary(runs) | {"called wrong": called_wrong(runs, reports)}
    if own := [run for text in texts for run in read_own(text)]:
        numbers["own documents"] = own_summary(own)
    print(json.dumps(numbers, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
