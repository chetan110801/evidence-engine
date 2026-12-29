"""Write what the page Quality shows, from the cases and from what the runs have left behind.

    python -m evals.quality

Nobody types a number in. What nobody has measured is `null`, and the page says so. A test
compares the file with the cases and the runs, so it can't grow old unnoticed.
"""

import json
from collections.abc import Iterable, Sequence
from math import comb
from pathlib import Path
from statistics import mean, median
from typing import Any

from evals import cases
from evidence_engine.records import Run
from evidence_engine.settings import get_settings

type Json = dict[str, Any]

FILE = Path(__file__).parents[1] / "web" / "lib" / "quality.json"
NAMES = {
    "anthropic/claude-haiku-5.5": "Claude Haiku 5.5",
    "openai/gpt-6-luna": "GPT-6 Luna",
    "deepseek/deepseek-v4.1-flash-1214": "DeepSeek V4.1 Flash",
}
WITH_A_MODEL = ("query", "judge")  # these steps cost money at the model's provider
UNTIL_THE_PAPERS = ("limit", "query", "search", "prepare")


def between(part: int, whole: int) -> list[int]:
    """In percent: with 95% certainty, the true share lies between these two.

    The exact interval of Clopper and Pearson. At its lower end, a result as high as ours would
    come in 2.5 of 100 tries, at its upper end one as low as ours.
    """

    def at_most(k: int, p: float) -> float:
        return sum(comb(whole, n) * p**n * (1 - p) ** (whole - n) for n in range(k + 1))

    percent = [n / 1000 for n in range(1001)]
    low = max((p for p in percent if 1 - at_most(part - 1, p) <= 0.025), default=0.0)
    high = min((p for p in percent if at_most(part, p) <= 0.025), default=1.0)
    return [round(100 * low), round(100 * high)]


def numbered() -> list[Path]:
    """Every run that asked a real model, the oldest first."""
    return sorted(f for f in cases.RUNS.glob("[0-9]*") if (f / "summary.json").exists())


def named(model: str) -> str:
    return NAMES.get(model, model)


def answers(folders: Iterable[Path]) -> Json | None:
    """How often a whole answer was wrong, in the newest run that asked everything anew."""
    for folder in reversed(list(folders)):
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        if not {"--all", "--live"} <= set(summary.get("command", "").split()):
            continue
        rows = [r for r in cases.records(folder) if r["expected"].get("label")]
        # "Not enough evidence" instead of a label says too little. That misleads nobody.
        fine = ("Not enough evidence", None)
        wrong = sum(r["label"] not in (r["expected"]["label"], *fine) for r in rows)
        return {
            "wrong": wrong,
            "of": len(rows),
            "between": between(wrong, len(rows)),
            "model": named(summary["model"]),
            "day": min(r["time"] for r in rows)[:10],
        }
    return None


def pairs(folders: Iterable[Path]) -> list[Json]:
    """SciFact: what a visitor would have seen for one claim and one paper, after our check."""
    found = []
    for folder in folders:
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        if "set" not in summary:
            continue
        rows = cases.records(folder)
        right = sum(r["shown"] == r["right"] for r in rows)
        less = sum(r["shown"] == "doesnt_say" != r["right"] for r in rows)
        found.append(
            {
                "set": summary["set"],
                "model": named(summary["model"]),
                "thinking": summary["thinking"] != "none",
                "todays": summary["model"] == get_settings().model
                and summary["thinking"] == "none",
                "pairs": len(rows),
                "right": right,
                "wrong_side": len(rows) - right - less,
                "between": between(len(rows) - right - less, len(rows)),
                "says_less": less,
                "marked": summary["quotes that the experts marked too"],
                "seconds": summary.get("seconds", {}).get("median"),
                "cost": summary["cost"],
                "day": summary["day"],
            }
        )
    return found


def requests(name: str) -> Json:
    """Time and money of real requests. Whether their answers were right is another question."""
    runs = [Run.model_validate(record) for record in cases.records(cases.RUNS / name)]
    done = [run for run in runs if run.problem is None]

    def sums(field: str, steps: Sequence[str]) -> list[float]:
        return [sum(getattr(s, field) for s in run.steps if s.name in steps) for run in done]

    lost = sum(dropped.what == "row" for run in done for dropped in run.dropped)
    return {
        "asked": len(runs),
        "answered": len(done),
        "quotes": lost + sum(len(run.judgements) for run in done),
        "quotes_refused": lost,
        "seconds": round(median(run.seconds for run in done), 1),
        "papers_after": round(median(sums("seconds", UNTIL_THE_PAPERS)), 1),
        "cost_model": round(mean(sums("cost", WITH_A_MODEL)), 4),
        "cost_search": round(mean(sums("cost", ("search",))), 4),
        "model": named(runs[0].model),
        "day": min(run.time for run in runs).date().isoformat(),
    }


def tried(case: cases.Case) -> Json:
    """One line of the table. A test runs all cases, and each one without a note has to pass."""
    return {
        "id": case.id,
        "text": case.text,
        "why": case.why.split(". ")[0].removesuffix(".") + ".",
        "label": case.expected.get("label"),
        "needs_a_paper": case.expected.get("key_paper_read", False),
        "mistake": " ".join(case.fails_today.values()) or None,
    }


def text() -> str:
    folders = numbered()
    shown = {
        "answers": answers(folders),
        "pairs": pairs(folders),
        "requests": requests("first-ten"),
        "cases": [tried(cases.load(case_id)) for case_id in cases.all_ids()],
    }
    return json.dumps(shown, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    FILE.write_text(text(), encoding="utf-8")
    print(f"wrote {FILE.name}")
