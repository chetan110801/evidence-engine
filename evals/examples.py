"""Write the examples that the page plays: when it opens, and when today's searches are used up.

    python -m evals.examples

They're the real events of saved cases, so the page can't promise more than the app does. An
example whose model reply was written by hand carries that mark, and the page says so. The page
builds on the same files, so a field that changes here and not there stops its type check.

Whoever keeps a new answer for one of these cases (`python -m evals --save`) gets its new
example, too.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

from evals import cases
from evidence_engine.pipeline import answer
from evidence_engine.records import Answer, Papers, Run, Step, StepDone
from evidence_engine.services.saved import SavedServices
from evidence_engine.settings import get_settings

CASES = ("power-posing", "two-languages", "fast-radio-bursts", "ganymede-mercury")
FOLDER = Path(__file__).parents[1] / "web" / "lib" / "examples"


async def example(case_id: str) -> dict[str, Any]:
    services = SavedServices(cases.load_saved(case_id))
    run = Run(
        request_id=case_id,
        text=cases.load(case_id).text,
        release="example",
        model=get_settings().model,
    )
    steps: list[StepDone] = [Step(name="limit").done(characters=len(run.text))]  # by the API
    others: dict[str, Any] = {}
    async for event in answer(run, services):
        match event:
            case StepDone():
                steps.append(event)
            case Papers():
                others["papers"] = event.model_dump(mode="json")
            case Answer():
                others["answer"] = event.model_dump(mode="json")
    took = {e.step: e.seconds for e in services.exchanges}
    for step in steps:  # a replay takes no time: these are the times of the real request
        step.seconds = took.get(step.name, 0.0)
    by = "hand" if any(e.by == "hand" for e in services.exchanges) else "app"
    return {
        "text": run.text,
        "by": by,
        "steps": [s.model_dump(mode="json") for s in steps],
    } | others


async def text(case_id: str) -> str:
    return json.dumps(await example(case_id), indent=1, ensure_ascii=False) + "\n"


async def write(case_id: str) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / f"{case_id}.json").write_text(await text(case_id), encoding="utf-8")


async def main() -> None:
    for case_id in CASES:
        await write(case_id)
    print(f"wrote {len(CASES)} examples")


if __name__ == "__main__":
    asyncio.run(main())
