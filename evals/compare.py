"""Compare two runs of the evals, case by case.

    python -m evals.compare evals/runs/0001 evals/runs/0002

Two totals of 40 cases differ by luck alone. But both runs had the same cases, so the ones that
came out the same say nothing, and only the others count. Works for SciFact's pairs too.
"""

import json
import sys
from collections import defaultdict
from collections.abc import Iterable
from math import comb
from pathlib import Path
from typing import Any

from evals.cases import records


def compare(old: Iterable[dict[str, Any]], new: Iterable[dict[str, Any]]) -> dict[str, Any]:
    before, after = _passed(old), _passed(new)
    both = sorted(before.keys() & after.keys())
    better = [case for case in both if after[case] > before[case]]
    worse = [case for case in both if after[case] < before[case]]
    return {
        "cases in both": len(both),
        "better": better,
        "worse": worse,  # each of them needs a written reason before a release
        "luck alone would do that": f"{by_luck(len(better), len(worse)):.0%} of the time",
    }


def _passed(all_records: Iterable[dict[str, Any]]) -> dict[str, float]:
    """For each case, the share of its runs that passed."""
    runs: dict[str, list[bool]] = defaultdict(list)
    for record in all_records:
        runs[record["case"]].append(record["passed"])
    return {case: sum(passed) / len(passed) for case, passed in runs.items()}


def by_luck(better: int, worse: int) -> float:
    """If there were no difference, each changed case would be better or worse like a thrown coin.
    How often would the coins fall at least this unevenly? (An exact sign test, both directions.)"""
    many, most = better + worse, max(better, worse)
    return min(1.0, 2 * sum(comb(many, n) for n in range(most, many + 1)) / 2**many)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    old, new = (records(Path(name)) for name in sys.argv[1:])
    if not old or not new:
        sys.exit("one of the folders holds no run")
    print(json.dumps(compare(old, new), indent=2, ensure_ascii=False))
