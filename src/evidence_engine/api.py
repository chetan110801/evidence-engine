"""The API: three addresses for questions to papers. Those for your own documents stand in
documents/api.py, and exist only where there is a database.

POST /v1/ask     a stream (Server-Sent Events): a `step` after each step, `papers` as soon as they
                 are there, and `answer` at the end. Or `problem`.
POST /v1/wrong   somebody says that an answer is wrong: its number, and one of five reasons.
GET  /health     "ok". The page calls it when it opens, so that a sleeping container wakes up.

    uvicorn --factory evidence_engine.api:create_app
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable
from contextlib import aclosing, asynccontextmanager, nullcontext
from http import HTTPStatus

import httpx2
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent

from evidence_engine.documents import api as documents
from evidence_engine.documents.files import Bucket, Files
from evidence_engine.documents.login import FirebaseLogin, Login, QueueLogin
from evidence_engine.documents.store import Store
from evidence_engine.documents.work import CloudTasks, Queue
from evidence_engine.logs import configure_logging
from evidence_engine.pipeline import DEADLINE, answer
from evidence_engine.records import Answer, Papers, Question, Report, Run
from evidence_engine.services.interface import Services
from evidence_engine.services.live import LiveServices
from evidence_engine.services.traces import Traces
from evidence_engine.settings import get_settings
from evidence_engine.steps.limit import VisitorLimit
from evidence_engine.steps.record import record_report
from evidence_engine.stream import stream

EVENTS: dict[type, str] = {Papers: "papers", Answer: "answer"}  # the names that the page knows
UPLOADS = 4  # at the same moment. Each holds a file of up to 20 MB in our memory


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
            app.state.askers = documents.question_limit()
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
        events = stream(
            run,
            run.text,
            wait=lambda: visitors.wait(_visitor(request)),
            answer=lambda: answer(run, request.app.state.services),
            names=EVENTS,
            traces=request.app.state.traces,
        )
        async with aclosing(events) as events:
            async for event in events:
                yield event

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


def _visitor(request: Request) -> str:
    """Who is asking, for the limit only: it stays in memory and never reaches a log.

    Cloud Run adds the address it saw at the end of this header. Whatever stands before it was
    sent along by the visitor and can be invented.
    """
    seen = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return seen or (request.client.host if request.client else "unknown")
