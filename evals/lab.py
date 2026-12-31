"""The lab: the real app on a laptop, to watch every step and to break one on purpose.

    uv run python -m evals.lab          then open http://localhost:8000/lab/

The same API and the same page as for visitors, and six things more. A switch breaks one part.
Every answer is judged by the rules of the evals. Below it stands what LangSmith gets of it. The
check can be tried alone. All cases can be run with one button. The links that Google would send by
mail stand there, too. None of this is in the container: evals/ is a folder that the app doesn't
know.

The question of a saved case gets its saved answers, as slowly as the real ones came. That never
costs anything. Every other question goes to the real services.

Accounts and projects need Docker, because the database and the login run in containers
(evals/laptop.py). Without it, everything else works. From your own documents, stand-ins answer for
free (evals/stand_ins.py), until somebody chooses the real models on the page.
"""

import asyncio
import copy
import json
import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx2
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from evals import cases, laptop
from evals.__main__ import run_case, scores
from evals.judges import rules
from evals.stand_ins import NUMBERS, StandIns
from evidence_engine.api import create_app
from evidence_engine.documents.files import Files
from evidence_engine.documents.login import Login
from evidence_engine.documents.store import OpenProject, Passage, Store
from evidence_engine.documents.work import Reader
from evidence_engine.pipeline import DEADLINE
from evidence_engine.records import ReadPaper, Run, Stance
from evidence_engine.services.interface import Json, OwnServices, ServiceError, Services
from evidence_engine.services.live import LiveServices
from evidence_engine.services.saved import ChangedRequestError, SavedServices
from evidence_engine.services.traces import trace, wanted
from evidence_engine.settings import get_settings
from evidence_engine.steps.check import check
from evidence_engine.steps.limit import VisitorLimit

PAGE = Path(__file__).parents[1] / "web" / "out"

# What can be broken, and what the app should then do. The page shows both texts.
BREAKS = {
    "nothing": ("Nothing", "Every part works."),
    "limit": (
        "Too many questions",
        "Step 1 turns the visitor away. Nothing else runs, so nothing is spent.",
    ),
    "model": (
        "The model is down",
        "Our code writes the search query itself. The papers still come, but no answer.",
    ),
    "form": (
        "The first form is broken",
        "Step 5 asks once more, and that works. Two calls, twice the price.",
    ),
    "slow": (
        "The model is too slow",
        "After 15 seconds step 5 is stopped. The papers stay, without an answer.",
    ),
    "quote": (
        "The model changes a quote",
        "Step 6 doesn't find that quote in the paper and refuses it. One paper fewer counts.",
    ),
    "search": (
        "The paper search is down",
        "It asks once more, then stops. The model isn't even asked for an answer.",
    ),
}


class LabStore(Store):
    """Knows the numbers of the stand-ins from those of the real model, because nobody can compare
    the two. After a change of sides, each document gets new ones, as after every change of the
    model (documents/store.py)."""

    real = False

    def _today(self, model: str) -> str:
        return model if self.real else "stand-ins"

    @staticmethod
    def _made_by(numbers: Sequence[float], model: str) -> str:
        return "stand-ins" if len(numbers) == NUMBERS else model

    async def project(
        self, login: str, project: UUID, model: str
    ) -> tuple[OpenProject, list[UUID]] | None:
        found = await super().project(login, project, self._today(model))
        if found is None:
            return None
        # Elsewhere, whoever waits is sent again after five minutes. The queue of a laptop takes
        # nobody twice, so it can be told at once.
        opened, forgotten = found
        reading = [one.id for one in opened.documents if one.state == "reading"]
        return opened, [*forgotten, *reading]

    async def without_embedding(self, document: UUID, model: str) -> list[Passage]:
        return await super().without_embedding(document, self._today(model))

    async def keep_embeddings(
        self, document: UUID, model: str, embeddings: Mapping[int, Sequence[float]]
    ) -> None:
        made_by = self._made_by(next(iter(embeddings.values())), model)
        await super().keep_embeddings(document, made_by, embeddings)

    async def find(
        self,
        login: str,
        project: UUID,
        question: str,
        embedding: Sequence[float],
        model: str,
        most: int,
    ) -> list[Passage]:
        made_by = self._made_by(embedding, model)
        return await super().find(login, project, question, embedding, made_by, most)


class LabServices:
    """The saved answers of a case, otherwise the real services. One part can be broken. From
    somebody's own documents, stand-ins answer, or the real models if somebody wants them."""

    def __init__(self, live: Services | None, pace: float, own: OwnServices | None) -> None:
        self._live = live
        self._pace = pace
        self._stand_ins, self._own = StandIns(), own
        self.real = False
        self.start("nothing", None)

    @property
    def own(self) -> OwnServices:
        return self._own if self._own and self.real else self._stand_ins

    def start(self, broken: str, case_id: str | None) -> None:
        """Before each question: which part is broken, and whose saved answers to use."""
        self.broken = broken
        self.case_id = case_id
        self.works: list[Json] = []  # what the search returned: the rules compare with it
        self._saved = SavedServices(cases.load_saved(case_id) if case_id else [])
        self._first_form = True

    async def search(self, params: dict[str, str]) -> Json:
        if self.broken == "search":
            raise ServiceError("search: HTTP 503")
        # A search is free, so it may go to the real service: without the model, our code writes
        # another query than the saved one.
        answer = await self._ask(lambda services: services.search(params), self._live)
        self.works = answer["results"]
        return answer

    async def embed(self, body: Json) -> Json:
        return await self.own.embed(body)

    async def rerank(self, body: Json) -> Json:
        return await self.own.rerank(body)

    async def model(self, step: str, body: Json) -> Json:
        if step == "answer":
            return await self.own.model(step, body)
        if self.broken == "model":
            raise ServiceError("model: HTTP 502")
        if self.broken == "slow" and step == "judge":
            await asyncio.sleep(2 * DEADLINE)  # the pipeline stops this long before
        live = None if self.case_id else self._live
        answer = await self._ask(lambda services: services.model(step, body), live)
        if step == "judge" and self.broken == "form" and self._first_form:
            self._first_form = False
            return _with_content(answer, lambda text: text[: len(text) // 2])
        if step == "judge" and self.broken == "quote":
            return _with_content(answer, _change_a_quote)
        return answer

    async def _ask(
        self, ask: Callable[[Services], Awaitable[Json]], otherwise: Services | None
    ) -> Json:
        try:
            answer = await ask(self._saved)
        except ChangedRequestError as error:
            if otherwise is None:
                raise ServiceError("there is no saved answer to this request") from error
            return await ask(otherwise)
        await asyncio.sleep(self._saved.exchanges[-1].seconds * self._pace)
        return answer


def _with_content(answer: Json, change: Callable[[str], str]) -> Json:
    """The same reply, but the model has written something else."""
    changed = copy.deepcopy(answer)
    message = changed["choices"][0]["message"]
    message["content"] = change(message["content"])
    return changed


def _change_a_quote(text: str) -> str:
    form = json.loads(text)
    for row in form["papers"]:
        if row["quote"]:
            longest = max(row["quote"].split(), key=len)
            row["quote"] = row["quote"].replace(longest, "certainly", 1)
            break
    return json.dumps(form, ensure_ascii=False)


class LabLimit(VisitorLimit):
    """A person who tries things out asks often. The switch brings the limit back."""

    def __init__(self, services: LabServices) -> None:
        super().__init__(at_once=1000, per_minute=1000, per_day=100_000)
        self._services = services

    def wait(self, visitor: str) -> float:
        return 60.0 if self._services.broken == "limit" else super().wait(visitor)


class Records(logging.Handler):
    """The last lines of the log, so that the page can show one in full."""

    def __init__(self) -> None:
        super().__init__()
        self.runs: dict[str, Json] = {}

    def emit(self, record: logging.LogRecord) -> None:
        run = getattr(record, "run", None)
        if run is None:  # a question to somebody's own documents
            return
        self.runs[run["request_id"]] = run
        if len(self.runs) > 50:
            self.runs.pop(next(iter(self.runs)))


class Switch(BaseModel):
    broken: str
    case: str | None = None


class Side(BaseModel):
    real: bool


class Try(BaseModel):
    abstract: str = Field(max_length=10_000)
    quote: str = Field(max_length=2_000)


@dataclass(frozen=True)
class OneRow:
    n: int
    stance: Stance
    quote: str


def try_the_check(abstract: str, quote: str) -> Json:
    """Step 6 for one paper and one quote: does it count, and if not, why?"""
    paper = ReadPaper(
        id="",
        doi=None,
        title="",
        year=None,
        journal=None,
        type="article",
        cited_by=0,
        retracted=False,
        abstract=abstract,
    )
    done = check("claim", [paper], [OneRow(1, "supports", quote)], [])
    if done.judgements:
        return {"counts": True, "sentence": done.judgements[0].quote, "why": None}
    return {"counts": False, "sentence": None, "why": done.dropped[0].why}


def judged(run: Json, works: list[Json], case_id: str | None) -> Json:
    """What the evals say about a request: the rules always, and for a case what it expects."""
    broken = {"rules_broken": rules.broken(Run.model_validate(run), works)}
    if case_id is None:
        return broken | {"expected": [], "fails_today": {}}
    case = cases.load(case_id)
    seen = run | {"key_paper_read": cases.key_paper_read(case, run["given"])}
    expected = [{"field": f, "right": v, "got": seen[f]} for f, v in case.expected.items()]
    return broken | {"expected": expected, "fails_today": case.fails_today}


def traced(given: Json) -> Json:
    """What leaves for LangSmith about this request, if there is a key."""
    run, settings = Run.model_validate(given), get_settings()
    lines = trace(run, settings.langsmith_project) if wanted(run) else []
    return {"trace": lines, "leaves": settings.langsmith_api_key is not None}


def create_lab(
    live: Services | None = None,
    pace: float = 1.0,
    login: Login | None = None,
    store: LabStore | None = None,
    files: Files | None = None,
    own: OwnServices | None = None,
) -> FastAPI:
    """`pace`: 1 answers as slowly as the real services did, 0 at once. `own`: the real models for
    somebody's own documents, if there is a key for them."""
    services = LabServices(live, pace, own)
    files = files or laptop.Folder()
    model = get_settings().embedding_model
    queue = laptop.HereAndNow(Reader(store, files, services, model)) if store else None
    app = create_app(
        services, LabLimit(services), login=login, store=store, files=files, queue=queue
    )
    records = Records()
    logging.getLogger("evidence_engine.request").addHandler(records)

    @app.get("/v1/lab")
    async def lab() -> dict[str, Any]:
        breaks = [{"name": n, "title": t, "expect": e} for n, (t, e) in BREAKS.items()]
        known = [cases.load(case_id) for case_id in cases.all_ids()]
        return {
            "breaks": breaks,
            "cases": [case.model_dump(include={"id", "text", "why"}) for case in known],
            "own": {"key": own is not None, "real": services.real} if store else None,
        }

    @app.post("/v1/lab/own")
    async def side(given: Side) -> None:
        """Who answers from somebody's own documents? The real models cost money."""
        if store is None or (given.real and own is None):
            raise HTTPException(409, "there is no key, or no database")
        services.real = store.real = given.real

    @app.get("/v1/lab/mails")
    async def mails() -> list[Json]:
        """What Google would send by mail. The stand-in for its login only writes it down."""
        try:
            return await laptop.mails()
        except httpx2.HTTPError:
            raise HTTPException(503, "the login isn't running") from None

    @app.post("/v1/lab/switch")
    async def switch(given: Switch) -> None:
        """The page calls this right before each question."""
        if given.broken not in BREAKS or given.case not in (None, *cases.all_ids()):
            raise HTTPException(422, "there is no such part or case")
        services.start(given.broken, given.case)

    @app.get("/v1/lab/records/{request_id}")
    async def one_record(request_id: str) -> Json:
        """Everything we keep about the last question, and what the evals say about it. The page
        asks as soon as it has the answer, and that's a moment before the record is written."""
        for _ in range(50):
            if request_id in records.runs:
                break
            await asyncio.sleep(0.02)
        if request_id not in records.runs:
            raise HTTPException(404, "there is no such record")
        run = records.runs[request_id]
        return run | judged(run, services.works, services.case_id) | traced(run)

    @app.post("/v1/lab/cases")
    async def all_cases() -> Json:
        """The same as `python -m evals --all --replay`: it tests our code, not the model."""
        done = [
            await run_case(cases.load(case_id), SavedServices(cases.load_saved(case_id)))
            for case_id in cases.all_ids()
        ]
        found = [record for _, record in done]
        return {"cases": found, "scores": scores(found, [run for run, _ in done])}

    @app.post("/v1/lab/check")
    async def one_check(given: Try) -> Json:
        return try_the_check(given.abstract, given.quote)

    if PAGE.exists():
        app.mount("/", StaticFiles(directory=PAGE, html=True))
    return app


async def main() -> None:
    print("Starting the database and the login ...")
    missing = await asyncio.to_thread(laptop.start)
    if missing:
        print(f"There are no accounts and no projects this time: {missing}")
    store = None if missing else LabStore(laptop.APP.format("evidence"))
    async with httpx2.AsyncClient(timeout=DEADLINE) as client:
        live = LiveServices(client, get_settings())
        own = live if get_settings().openrouter_api_key else None
        app = create_lab(live, login=laptop.LaptopLogin(), store=store, own=own)
        # Only this laptop can reach it: a stranger could spend our money. The second line is for a
        # website that points its own name at this laptop, open in the browser at the same time.
        config = uvicorn.Config(app, host="127.0.0.1", port=8000, access_log=False)
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
        print("The lab: http://localhost:8000/lab/")
        await uvicorn.Server(config).serve()


if __name__ == "__main__":
    asyncio.run(main())
