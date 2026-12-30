"""The API: three addresses for questions to papers. Those for your own documents stand in
documents/api.py, and exist only where there is a database.

POST /v1/ask     a stream (Server-Sent Events): a `step` after each step, `papers` as soon as they
                 are there, and `answer` at the end. Or `problem`.
POST /v1/wrong   somebody says that an answer is wrong: its number, and one of five reasons.
GET  /health     "ok". The page calls it when it opens, so that a sleeping container wakes up.

    uvicorn --factory evidence_engine.api:create_app
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterable
from contextlib import aclosing, asynccontextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx2
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from evidence_engine.documents import api as documents
from evidence_engine.documents.files import Bucket, Files
from evidence_engine.documents.login import FirebaseLogin, Login, QueueLogin
from evidence_engine.documents.store import Store
from evidence_engine.documents.work import CloudTasks, Queue
from evidence_engine.logs import configure_logging, request_id
from evidence_engine.pipeline import DEADLINE, Event, answer
from evidence_engine.records import Answer, Papers, Problem, Report, Run, StepDone
from evidence_engine.services.interface import Services
from evidence_engine.services.live import LiveServices
from evidence_engine.services.traces import Traces
from evidence_engine.settings import get_settings
from evidence_engine.steps.limit import VisitorLimit, wrong_with
from evidence_engine.steps.record import record, record_report

log = logging.getLogger(__name__)

# The names that the page knows. A renamed class must not change them.
EVENTS: dict[type, str] = {
    StepDone: "step",
    Papers: "papers",
    Answer: "answer",
    Problem: "problem",
}


UPLOADS = 4  # at the same moment. Each holds a file of up to 20 MB in our memory


class Question(BaseModel):
    text: str = Field(max_length=5000)  # far above our limit, whose message is friendlier


def create_app(
    services: Services | None = None,
    limit: VisitorLimit | None = None,
    *,
    traces: bool = True,
    login: Login | None = None,
    store: Store | None = None,
    files: Files | None = None,
    queue: Queue | None = None,
) -> FastAPI:
    """The live app, or one with other services for tests, the lab and the load test."""
    settings = get_settings()
    visitors = limit or VisitorLimit()
    reporters = VisitorLimit()  # of its own, so that a report never costs a question
    if store is None and settings.database_url:
        store = Store(settings.database_url.get_secret_value())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        configure_logging(settings.log_level, settings.log_format)
        # One client for all searches: it keeps connections open, which saves a handshake each time.
        # The pipeline sets the real time limits; this one only catches a bug. LangChain's client
        # does the same for the model.
        async with httpx2.AsyncClient(timeout=DEADLINE) as client, store or nullcontext():
            app.state.services = services or LiveServices(client, settings)
            app.state.traces = Traces(client, settings) if traces else None
            app.state.login = login or FirebaseLogin(client, settings.firebase_project or "")
            app.state.store = store
            here, account = settings.api_address or "", settings.work_account or ""
            app.state.files = files or Bucket(client, settings.files_bucket or "")
            app.state.queue = queue or CloudTasks(client, settings.work_queue or "", here, account)
            app.state.queue_login = QueueLogin(client, here, account)
            app.state.uploads = asyncio.Semaphore(UPLOADS)
            yield

    app = FastAPI(title="Evidence Engine", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.page_origin],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-File-Name"],
    )

    @app.exception_handler(RequestValidationError)
    async def unreadable(request: Request, error: RequestValidationError) -> PlainTextResponse:
        """FastAPI's own answer repeats what came in, and breaks where that can't be written."""
        return PlainTextResponse("unreadable", HTTPStatus.UNPROCESSABLE_CONTENT)

    @app.get("/health", response_class=PlainTextResponse)
    async def health() -> str:
        return "ok"

    @app.post("/v1/ask", response_class=EventSourceResponse)
    async def ask(question: Question, request: Request) -> AsyncIterable[ServerSentEvent]:
        run = Run(text=question.text.strip(), release=settings.release, model=settings.model)
        request_id.set(run.request_id)
        answered = False
        try:
            with run.step("limit") as step:
                wrong = wrong_with(run.text)
                wait = 0.0 if wrong else visitors.wait(_visitor(request))
            yield _event(step.done(characters=len(run.text)))
            if wrong or wait:
                run.problem = wrong or "slow_down"
                until = datetime.now(UTC) + timedelta(seconds=wait) if wait else None
                yield _event(Problem(request_id=run.request_id, reason=run.problem, until=until))
                return
            async with aclosing(answer(run, request.app.state.services)) as events:
                async for event in events:
                    answered = isinstance(event, Answer)
                    yield _event(event)
        except Exception:  # a bug of ours: the visitor gets a sentence, we get the traceback
            log.exception("the request broke")
            run.problem = "broken"
            yield _event(Problem(request_id=run.request_id, reason=run.problem))
        finally:  # also when the visitor closes the page: then this function is stopped here
            run.left = not answered and run.problem is None
            record(run)
            if request.app.state.traces:
                await request.app.state.traces.send(run)

    @app.post("/v1/wrong", status_code=HTTPStatus.NO_CONTENT)
    async def wrong(report: Report, request: Request) -> None:
        if reporters.wait(_visitor(request)):
            raise HTTPException(HTTPStatus.TOO_MANY_REQUESTS)
        record_report(report)

    if store:
        app.include_router(documents.router)
        if queue is None:  # Google's queue calls from outside. Any other one is inside the program
            app.include_router(documents.work)
    return app


def _event(event: Event) -> ServerSentEvent:
    """Written here, not by FastAPI later: what can't be sent then breaks where we notice it."""
    return ServerSentEvent(event=EVENTS[type(event)], raw_data=event.model_dump_json())


def _visitor(request: Request) -> str:
    """Who is asking, for the limit only: it stays in memory and never reaches a log.

    Cloud Run adds the address it saw at the end of this header. Whatever stands before it was
    sent along by the visitor and can be invented.
    """
    seen = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return seen or (request.client.host if request.client else "unknown")
