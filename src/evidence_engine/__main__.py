"""Ask in the terminal.

    python -m evidence_engine "Power posing increases testosterone"

Prints each step when it's done, the papers, then the checked answer. Exit code 0: an answer,
1: a problem.
"""

import asyncio
import sys

import httpx2

from evidence_engine.pipeline import DEADLINE, Event, answer
from evidence_engine.records import Answer, Papers, Problem, Run, StepDone
from evidence_engine.services.live import LiveServices
from evidence_engine.settings import get_settings
from evidence_engine.steps.limit import wrong_with

WARNING = "Made from paper abstracts. It can be wrong. Open the papers before you rely on it."


def show(event: Event) -> str:
    match event:
        case StepDone():
            out = ", ".join(f"{name} {value}" for name, value in event.out.items())
            trouble = f"   ({event.problem})" if event.problem else ""
            return f"{event.name:8} {event.seconds:5.1f} s   ${event.cost:.4f}   {out}{trouble}"
        case Problem():
            until = f" New ones from {event.until:%H:%M} UTC." if event.until else ""
            return f"PROBLEM: {event.reason}.{until}"
        case Papers():
            lines = [f"[{p.n}] {p.title} ({p.year})\n    {p.link}" for p in event.papers]
            lines += [f"RETRACTED, not counted: {p.title} ({p.year})" for p in event.retracted]
            return "\n".join(lines or ["No papers found."])
        case Answer():
            lines = [f"{event.label or 'ANSWER'}"]
            if event.kind == "claim":
                lines[0] += f"   {event.supports} supports, {event.contradicts} contradicts"
            lines += [s.text + "".join(f" [{n}]" for n in s.papers) for s in event.sentences]
            lines += [f'  [{j.paper}] {j.stance}: "{j.quote}"' for j in event.judgements]
            return "\n".join([*lines, "", WARNING, f"({event.model}, release {event.release})"])


async def ask(text: str) -> int:
    settings = get_settings()
    run = Run(text=text, release=settings.release, model=settings.model)
    async with httpx2.AsyncClient(timeout=DEADLINE) as client:
        async for event in answer(run, LiveServices(client, settings)):
            print(show(event), end="\n\n")
    return 1 if run.problem else 0


def main() -> int:
    text = " ".join(sys.argv[1:]).strip()
    if wrong := wrong_with(text):
        print(f'{wrong}. Usage: python -m evidence_engine "a question or a claim"', file=sys.stderr)
        return 1
    return asyncio.run(ask(text))


if __name__ == "__main__":
    sys.exit(main())
