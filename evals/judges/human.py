"""A person as a judge, and the check of the other judge.

    python -m evals.judges.human evals/runs/0001

Shows every sentence of a run with its quotes and asks for a verdict. The verdicts of the model
stay hidden until the end: whoever has seen them tends to agree with them.
"""

import json
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from evals.cases import records

ANSWERS = {"y": "yes", "p": "partly", "n": "no"}
TRUSTED_FROM = 0.6  # a common threshold for "substantial agreement"


def kappa(a: Sequence[str], b: Sequence[str]) -> float:
    """Cohen's kappa: how far two judges agree beyond what chance alone would give.

    Plain agreement misleads. If 90 of 100 sentences are fine, a judge that always says "yes"
    agrees 90% of the time and has understood nothing. Its kappa is 0.
    """
    if not a or len(a) != len(b):
        raise ValueError("both judges need a verdict for the same sentences")
    same = sum(x == y for x, y in zip(a, b, strict=True)) / len(a)
    ours, theirs = Counter(a), Counter(b)
    by_chance = sum(ours[v] * theirs[v] for v in ours) / len(a) ** 2
    return 1.0 if by_chance == 1 else round((same - by_chance) / (1 - by_chance), 3)


def judge_run(folder: Path, ask: Callable[[str], str] = input) -> list[dict[str, Any]]:
    """Ask a person about every sentence. What's already judged isn't asked again."""
    file = folder / "human.json"
    done = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
    known = {(d["case"], d["sentence"]) for d in done}
    for record in records(folder):
        quotes = {j["paper"]: j["quote"] for j in record["judgements"]}
        for sentence in record["sentences"]:
            if (record["case"], sentence["text"]) in known:
                continue
            print(f"\n{record['text']}\n  SENTENCE  {sentence['text']}")
            for n in sentence["papers"]:
                print(f"  QUOTE [{n}] {quotes[n]}")
            verdict = None
            while verdict is None:
                verdict = ANSWERS.get(ask("Does it follow? y / p(artly) / n: ").strip().lower())
            done.append({"case": record["case"], "sentence": sentence["text"], "human": verdict})
            file.write_text(json.dumps(done, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return done


def agreement(folder: Path, done: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare the person with the model, sentence by sentence."""
    model = {
        (record["case"], review["sentence"]): review["follows"]
        for record in records(folder)
        for review in record.get("reviews", [])
    }
    both = [(d["human"], model[k]) for d in done if (k := (d["case"], d["sentence"])) in model]
    if not both:
        return {"compared": 0}
    value = kappa([h for h, _ in both], [m for _, m in both])
    return {"compared": len(both), "kappa": value, "trusted": value >= TRUSTED_FROM}


if __name__ == "__main__":
    run_folder = Path(sys.argv[1])
    verdicts = judge_run(run_folder)
    print(f"\n{dict(Counter(v['human'] for v in verdicts))}")
    print(f"model and person: {agreement(run_folder, verdicts)}")
