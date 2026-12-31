"""Ask a running app three questions with known answers, before any visitor gets this release.

    python -m evals.smoke https://...
    python -m evals.smoke https://... --projects      it also has accounts and documents

The tests ran against saved answers. This is the first time that the new container meets the real
keys, the real search and the real model. Exit code 0: send the visitors over, 1: don't.
"""

import asyncio
import sys
from http import HTTPStatus
from uuid import uuid4

import httpx2

from evals import cases
from evals.client import ask

CASES = ("ganymede-mercury", "power-posing", "fast-radio-bursts")


async def mistakes(client: httpx2.AsyncClient) -> list[str]:
    found = []
    for case in map(cases.load, CASES):
        events = {name: data async for name, data in ask(client, case.text)}
        answer = events.get("answer")
        if "papers" not in events or answer is None:
            reason = events.get("problem", {}).get("reason", "the stream ended early")
            found.append(f"{case.id}: no answer, {reason}")
            continue
        wrong = {k: answer[k] for k, v in case.expected.items() if k in answer and answer[k] != v}
        if wrong:
            found.append(f"{case.id}: expected {case.expected}, got {wrong}")
    return found


async def main(address: str, *more: str) -> int:
    async with httpx2.AsyncClient(base_url=address, timeout=60) as client:
        (await client.get("/health")).raise_for_status()
        found = await mistakes(client)
        if "--projects" in more:
            # Both doors are there, and both are closed: people's, and the one of our queue.
            for door in (client.get("/v1/projects"), client.post(f"/v1/work/{uuid4()}")):
                reply = await door
                if reply.status_code != HTTPStatus.UNAUTHORIZED:
                    found.append(f"{reply.url.path}: {reply.status_code}, but nobody has logged in")
    print("\n".join(found) or f"{len(CASES)} questions, {len(CASES)} good answers")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(*sys.argv[1:])))
