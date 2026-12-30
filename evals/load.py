"""How many visitors at the same moment? The real API over HTTP, with fake services behind it.

    python -m evals.load 20

The fakes answer with a saved case after the time that the real services need. So this measures
our own code and server, costs nothing and loads nobody else's machines.
"""

import asyncio
import json
import logging
import sys
import time

import httpx2
import uvicorn

from evals import cases
from evals.client import ask
from evidence_engine.api import create_app
from evidence_engine.monitor import percentile
from evidence_engine.services.interface import Json
from evidence_engine.steps.limit import VisitorLimit

SECONDS = {"query": 1.0, "search": 1.1, "judge": 6.0}  # the search is measured, the others guessed


class SlowServices:
    """Answers every request with the saved answers of one case, as slowly as the real ones."""

    def __init__(self, case_id: str, seconds: dict[str, float]) -> None:
        self._answers = {e.step: e.answer for e in cases.load_saved(case_id)}
        self._seconds = seconds

    async def search(self, params: dict[str, str]) -> Json:
        return await self.model("search", params)

    async def model(self, step: str, body: Json | dict[str, str]) -> Json:
        await asyncio.sleep(self._seconds[step])
        return self._answers[step]


async def visit(client: httpx2.AsyncClient, visitor: int) -> tuple[bool, float, float]:
    """One visitor: did an answer come, and after how many seconds the papers and the answer?"""
    start, papers = time.perf_counter(), 0.0
    address = f"10.0.{visitor // 250}.{visitor % 250}"
    async for name, _ in ask(client, "any", address):
        if name == "papers":
            papers = time.perf_counter() - start
        if name == "answer":
            return True, papers, time.perf_counter() - start
    return False, papers, time.perf_counter() - start


async def main(visitors: int, seconds: dict[str, float] = SECONDS) -> Json:
    app = create_app(SlowServices("power-posing", seconds), VisitorLimit(), traces=False)
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_config=None))  # 0: any free one
    running = asyncio.create_task(server.serve())
    while not server.started:  # noqa: ASYNC110 - uvicorn has no event for it
        await asyncio.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    limits = httpx2.Limits(max_connections=None)
    async with httpx2.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", timeout=60, limits=limits
    ) as client:
        start = time.perf_counter()
        results = await asyncio.gather(*(visit(client, n) for n in range(visitors)))
        took = time.perf_counter() - start
    server.should_exit = True
    await running
    return {
        "visitors at once": visitors,
        "answered": sum(ok for ok, _, _ in results),
        "seconds to the papers, 95 of 100": round(percentile((p for _, p, _ in results), 95), 2),
        "seconds to the answer, 95 of 100": round(percentile((a for _, _, a in results), 95), 2),
        "without any load": round(sum(seconds.values()), 2),
        "answers a second": round(visitors / took, 1),
    }


if __name__ == "__main__":
    logging.getLogger("evidence_engine.request").setLevel(logging.ERROR)  # one line each
    print(json.dumps(asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)), indent=2))
