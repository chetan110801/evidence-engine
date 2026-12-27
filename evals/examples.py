"""Write the examples that the page shows: when it opens, and when today's searches are used up.

    python -m evals.examples

They're the real events of saved cases, so the page can't promise more than the app does. An
example whose model reply was written by hand carries that mark, and the page says so. The page
builds on the same file, so a field that changes here and not there stops its type check.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

from evals import cases
from evidence_engine.pipeline import answer
from evidence_engine.records import Run
from evidence_engine.services.saved import SavedServices
from evidence_engine.settings import get_settings

CASES = ("power-posing", "fast-radio-bursts", "ganymede-mercury")
FILE = Path(__file__).parents[1] / "web" / "lib" / "examples.json"


async def example(case_id: str) -> dict[str, Any]:
    services = SavedServices(cases.load_saved(case_id))
    run = Run(
        request_id=case_id,
        text=cases.load(case_id).text,
        release="example",
        model=get_settings().model,
    )
    papers, answered = [
        event.model_dump(mode="json") async for event in answer(run, services)
    ]  # fmt: skip
    for measured in ("seconds", "cost"):  # a replay takes no time and costs nothing
        del answered["how"][measured]
    by = "hand" if any(e.by == "hand" for e in services.exchanges) else "app"
    return {"text": run.text, "by": by, "papers": papers, "answer": answered}


async def text() -> str:
    all_of_them = [await example(case_id) for case_id in CASES]
    return json.dumps(all_of_them, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    FILE.write_text(asyncio.run(text()), encoding="utf-8")
    print(f"wrote {len(CASES)} examples")
