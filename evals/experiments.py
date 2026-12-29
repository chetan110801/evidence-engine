"""Put a measurement into LangSmith, as an experiment.

    python -m evals.experiments evals/runs/0003 evals/runs/0005

There, two versions stand side by side, row by row: which pair did one of them read correctly, and
the other one not? The measurement itself stays in its folder, and LangSmith gets a copy. With a
key, each new one goes there by itself.

It's one documented request: https://docs.langchain.com/langsmith/upload-existing-experiments
LangSmith's own `evaluate` would run the cases for us. But it takes the name and the e-mail address
of whoever runs it from git and sends them along.
"""

import json
import sys
import uuid
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2

from evals.cases import records
from evidence_engine.settings import get_settings

type Json = dict[str, Any]


def send(folder: Path) -> bool:
    """Did it arrive? If not, nothing is lost: the command above sends it later."""
    settings, body = get_settings(), experiment(folder)
    key = settings.langsmith_api_key
    try:
        answer = httpx2.post(
            f"{settings.langsmith_endpoint}/api/v1/datasets/upload-experiment",
            headers={"x-api-key": key.get_secret_value() if key else ""},
            json=body,
            timeout=60,
        )
        why = "" if answer.is_success else f"HTTP {answer.status_code} {answer.text[:500]}"
    except httpx2.HTTPError as error:
        why = type(error).__name__  # its text can hold the key
    if why:
        print(f"{folder.name} isn't in LangSmith: {why}", file=sys.stderr)
    else:
        print(f"{folder.name} is in LangSmith, in the data set {body['dataset_name']!r}")
    return not why


def experiment(folder: Path) -> Json:
    """The measurement in LangSmith's form."""
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    of_pairs = "set" in summary
    data_set = f"evidence-engine, {f'SciFact {summary["set"]}' if of_pairs else 'whole answers'}"
    # The first measurements have kept their day only, and not the time of each row.
    day = f"{summary.get('day')}T00:00:00+00:00"

    rows, times, seen = list[Json](), list[datetime](), Counter[str]()
    for record in records(folder):
        row = _pair(record) if of_pairs else _case(record)
        began = datetime.fromisoformat(record.get("time", day))
        ended = began + timedelta(seconds=record.get("seconds", 0))
        times += [began, ended]
        # The same case has the same number in every experiment: that's how two of them can stand
        # side by side. A case that was changed is another case.
        case = json.dumps([data_set, row["inputs"], row["expected_outputs"]], sort_keys=True)
        seen[case] += 1  # with --times 3, each case comes three times
        row["row_id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{case} {seen[case]}"))
        rows.append(row | {"start_time": began.isoformat(), "end_time": ended.isoformat()})

    thinking = ", thinking" if summary.get("thinking", "none") != "none" else ""
    return {
        "experiment_name": f"{folder.name} {summary['model'].split('/')[-1]}{thinking}",
        "experiment_metadata": summary,
        "experiment_start_time": min(times).isoformat(),
        "experiment_end_time": max(times).isoformat(),
        "dataset_name": data_set,
        "results": rows,
    }


def _pair(record: Json) -> Json:
    """One claim and one paper of SciFact. Its texts may be passed on (evals/scifact.py)."""
    claim, paper = record["case"].rsplit(" | ", 1)
    misled = record["shown"] not in (record["right"], "doesnt_say")
    return {
        "inputs": {"claim": claim, "paper": paper},
        "expected_outputs": {"stance": record["right"]},
        "actual_outputs": {"stance": record["said"], "quote": record["quote"]},
        "evaluation_scores": [
            {"key": "read correctly", "score": int(record["passed"])},
            {"key": "a false side", "score": int(misled)},  # what a visitor would have seen
        ],
    }


def _case(record: Json) -> Json:
    """One of our cases, answered from its question to its label."""
    got = {field: record.get(field) for field in record["expected"]}
    answer = {"label": record["label"], "answer": [row["text"] for row in record["sentences"]]}
    return {
        "run_name": record["case"],
        "inputs": {"text": record["text"]},
        "expected_outputs": record["expected"],
        "actual_outputs": got | answer,
        "evaluation_scores": [
            {"key": "passed", "score": int(record["passed"])},
            {"key": "a rule broken", "score": int(bool(record["rules_broken"]))},
        ],
        # Not the crash itself: it names folders of this machine.
        "error": "broken" if record["crash"] else record["problem"],
        "run_metadata": {name: record[name] for name in ("request_id", "query_by", "cost")},
    }


def main(names: list[str]) -> int:
    folders = [Path(name) for name in names]
    if not folders or not all((folder / "summary.json").exists() for folder in folders):
        print("which measurement? A folder in evals/runs with a summary.json", file=sys.stderr)
        return 2
    if get_settings().langsmith_api_key is None:
        print("LANGSMITH_API_KEY isn't set", file=sys.stderr)
        return 2
    arrived = [send(folder) for folder in folders]
    return int(not all(arrived))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
