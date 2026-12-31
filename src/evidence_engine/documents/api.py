"""The addresses for your own documents. Each of them needs a login token.

GET, POST            /v1/projects                  my projects, a new one
GET, PATCH, DELETE   /v1/projects/{id}             one of them, with its documents
POST                 /v1/projects/{id}/documents   a file, as it is. Its name stands in a header
POST                 /v1/projects/{id}/ask         a question. Returns a stream (stream.py): a
                                                   `step` after each step, `spots` once the best
                                                   places are known, and `answer` or `problem`
GET, DELETE          /v1/documents/{id}            its text, or with ?at=12 what's around there
POST                 /v1/work/{id}                 only for our queue: read this document

If something can't be done, the reply is `{"detail": "..."}` with one word, and the page has a
sentence for each. Somebody else's project and one that doesn't exist get the same reply.
"""

import asyncio
import hashlib
import logging
import unicodedata
import uuid
from collections.abc import AsyncIterable, Callable, Coroutine
from contextlib import aclosing
from http import HTTPStatus
from typing import Annotated, Any
from urllib.parse import unquote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import AfterValidator, BaseModel, Field
from starlette.requests import ClientDisconnect

from evidence_engine.documents.asking.pipeline import answer
from evidence_engine.documents.asking.records import OwnAnswer, Spots
from evidence_engine.documents.files import Files
from evidence_engine.documents.google import GoogleDownError
from evidence_engine.documents.login import LoginDownError, NotLoggedInError, Person
from evidence_engine.documents.reading.kinds import Kind, kind_of
from evidence_engine.documents.store import (
    BusyError,
    Document,
    OpenDocument,
    OpenProject,
    Project,
    RefusedError,
    Store,
    StoreDownError,
)
from evidence_engine.documents.work import Queue, Reader, empty_trash
from evidence_engine.logs import request_id
from evidence_engine.records import Asked, Question
from evidence_engine.services.interface import OwnServices, ServiceError
from evidence_engine.services.interface import RefusedError as RefusedModelError
from evidence_engine.settings import get_settings
from evidence_engine.steps.limit import VisitorLimit
from evidence_engine.stream import stream

log = logging.getLogger(__name__)

MOST_BYTES = 20_000_000  # of one file
MOST_NAME = 200  # signs of its name. The rest is cut off
AROUND = 2  # so many passages before and after a place somebody opens. About a page on each side
EVENTS: dict[type, str] = {Spots: "spots", OwnAnswer: "answer"}  # the names that the page knows


class _Route(APIRoute):
    """Every failure gets a reply that the page can read. A bug that gets out of here would be
    answered without CORS, and the browser would tell the visitor that they're offline."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def safely(request: Request) -> Response:
            request_id.set(uuid.uuid4().hex[:12])
            try:
                return await handle(request)
            except HTTPException, RequestValidationError:
                raise  # they have their reply already
            except ClientDisconnect:  # they have stopped an upload. Nobody reads this reply
                return Response(status_code=HTTPStatus.BAD_REQUEST)
            except BusyError:  # the queue has called twice. It comes back later
                return JSONResponse({"detail": "busy"}, HTTPStatus.SERVICE_UNAVAILABLE)
            except (StoreDownError, LoginDownError, GoogleDownError) as error:
                why = f"{type(error).__name__}: {error}"
                log.warning("projects can't be reached", extra={"why": why})
                return JSONResponse({"detail": "projects_down"}, HTTPStatus.SERVICE_UNAVAILABLE)
            except ServiceError as error:  # only our queue gets to see this. It comes back later
                # Refused: a key is wrong, or our request is. A person has to look at that.
                level = logging.ERROR if isinstance(error, RefusedModelError) else logging.WARNING
                log.log(level, "a model can't be reached", extra={"why": str(error)})
                return JSONResponse({"detail": "model_down"}, HTTPStatus.SERVICE_UNAVAILABLE)
            except Exception:
                log.exception("the request broke")
                return JSONResponse({"detail": "broken"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        return safely


router = APIRouter(prefix="/v1", route_class=_Route)
work = APIRouter(prefix="/v1", route_class=_Route)


def _token(request: Request) -> str:
    kind, _, token = request.headers.get("authorization", "").partition(" ")
    if kind.lower() != "bearer":
        raise NotLoggedInError("no token")
    return token


def _refused() -> HTTPException:
    return HTTPException(HTTPStatus.UNAUTHORIZED, "log_in", {"WWW-Authenticate": "Bearer"})


async def _who(request: Request) -> Person:
    """Only the token says who somebody is. No address and no field of a form ever does."""
    try:
        token = _token(request)
        return await request.app.state.login.who(token)
    except NotLoggedInError:
        raise _refused() from None


async def _our_queue(request: Request) -> None:
    try:
        token = _token(request)
        await request.app.state.queue_login.check(token)
    except NotLoggedInError as error:
        log.warning("a stranger wants to be our queue", extra={"why": str(error)})
        raise _refused() from None


def _store(request: Request) -> Store:
    return request.app.state.store


def _files(request: Request) -> Files:
    return request.app.state.files


def _queue(request: Request) -> Queue:
    return request.app.state.queue


def _services(request: Request) -> OwnServices:
    return request.app.state.services


Me = Annotated[Person, Depends(_who)]
Here = Annotated[Store, Depends(_store)]
Shelf = Annotated[Files, Depends(_files)]
Line = Annotated[Queue, Depends(_queue)]
Outside = Annotated[OwnServices, Depends(_services)]


def _one_line(text: str) -> str:
    """A name without line breaks and double blanks. What a database can't keep is refused.
    An "ü" can be one sign, or a "u" and two dots. A Mac takes the second, and a search would then
    find only one of them."""
    text = unicodedata.normalize("NFC", " ".join(text.split()))
    if any(unicodedata.category(sign) in ("Cc", "Cs") for sign in text):
        raise ValueError("a sign that nobody can see")
    return text


class Named(BaseModel):
    name: Annotated[str, AfterValidator(_one_line), Field(min_length=1, max_length=80)]


def _not_there() -> HTTPException:
    return HTTPException(HTTPStatus.NOT_FOUND, "not_there")


@router.get("/projects")
async def projects(me: Me, store: Here) -> list[Project]:
    return await store.projects(me.login)


@router.post("/projects", status_code=HTTPStatus.CREATED)
async def new_project(given: Named, me: Me, store: Here) -> Project:
    made = await store.new_project(me.login, given.name)
    if made is None:
        raise HTTPException(HTTPStatus.CONFLICT, "too_many_projects")
    return made


@router.get("/projects/{project}")
async def one_project(project: UUID, me: Me, store: Here, queue: Line) -> OpenProject:
    found = await store.project(me.login, project, get_settings().embedding_model)
    if found is None:
        raise _not_there()
    opened, forgotten = found
    for document in forgotten:  # the program or the queue has lost them. Now they're found again
        await _enqueue(queue, document)
    return opened


@router.patch("/projects/{project}")
async def rename_project(project: UUID, given: Named, me: Me, store: Here) -> Project:
    renamed = await store.rename_project(me.login, project, given.name)
    if renamed is None:
        raise _not_there()
    return renamed


@router.delete("/projects/{project}", status_code=HTTPStatus.NO_CONTENT)
async def delete_project(project: UUID, me: Me, store: Here, files: Shelf) -> None:
    if not await store.delete_project(me.login, project):
        raise _not_there()
    await empty_trash(store, files)


# ---------------------------------------------------------------- questions
def question_limit() -> VisitorLimit:
    """For one account. Whoever reads an answer needs half a minute for it."""
    return VisitorLimit(at_once=10, per_minute=2, per_day=50)


async def _own_project(project: UUID, me: Me, store: Here) -> UUID:
    """Before the stream begins: once it has, a status can't be sent any more."""
    if not await store.has_project(me.login, project):
        raise _not_there()
    return project


@router.post("/projects/{project}/ask", response_class=EventSourceResponse)
async def ask(
    project: Annotated[UUID, Depends(_own_project)],
    given: Question,
    me: Me,
    store: Here,
    services: Outside,
    request: Request,
) -> AsyncIterable[ServerSentEvent]:
    settings, state = get_settings(), request.app.state
    # A database can't keep a sign without a number, and an "ü" is one sign (reading/blocks.py).
    question = unicodedata.normalize("NFC", given.text.replace("\0", "")).strip()
    run = Asked(
        release=settings.release,
        model=settings.model,
        embedding_model=settings.embedding_model,
        rerank_model=settings.rerank_model,
    )
    events = stream(
        run,
        question,
        wait=lambda: state.askers.wait(me.login),
        answer=lambda: answer(run, question, me.login, project, store, services),
        names=EVENTS,
        traces=state.traces,
    )
    async with aclosing(events) as events:
        async for event in events:
            yield event


# ---------------------------------------------------------------- documents
def _file_name(request: Request) -> str:
    """A header can hold plain letters only, so the page has encoded it as in an address."""
    try:
        name = _one_line(unquote(request.headers.get("x-file-name", ""), errors="strict"))
    except ValueError:
        name = ""
    if not name:
        raise HTTPException(HTTPStatus.UNPROCESSABLE_CONTENT, "unreadable")
    return name[:MOST_NAME]


async def _received(request: Request) -> bytes:
    """The file, but never more than one may have, whatever its sender says about its size."""
    said = request.headers.get("content-length", "")
    file = bytearray()
    if not (said.isdigit() and int(said) > MOST_BYTES):
        async for part in request.stream():
            file += part
            if len(file) > MOST_BYTES:
                break
        else:
            return bytes(file)
    raise HTTPException(HTTPStatus.CONTENT_TOO_LARGE, "too_big")


def _looked_at(file: bytes) -> tuple[Kind | None, bytes]:
    return kind_of(file), hashlib.sha256(file).digest()


async def _enqueue(queue: Queue, document: UUID) -> None:
    """If the queue is down, the document waits. Whoever looks at the project next puts it in."""
    try:
        await queue.add(document)
    except GoogleDownError as error:
        log.warning("the queue is down", extra={"why": str(error)})


@router.post("/projects/{project}/documents", status_code=HTTPStatus.CREATED)
async def new_document(
    project: UUID, request: Request, me: Me, store: Here, files: Shelf, queue: Line
) -> Document:
    """It's safe when this returns. The rest happens while nobody waits (work.py)."""
    if not me.confirmed:  # otherwise a program could make a thousand accounts and fill them
        raise HTTPException(HTTPStatus.FORBIDDEN, "confirm_first")
    name = _file_name(request)
    async with request.app.state.uploads:  # a few at a time: each file lies in our memory
        file = await _received(request)
        kind, fingerprint = await asyncio.to_thread(_looked_at, file)
        if not file.strip():
            raise HTTPException(HTTPStatus.UNPROCESSABLE_CONTENT, "no_text")
        if kind is None:
            raise HTTPException(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "wrong_kind")
        try:
            made, place = await store.new_document(
                me.login, project, name, kind, len(file), fingerprint
            )
        except RefusedError as error:
            if str(error) == "not_there":
                raise _not_there() from None
            raise HTTPException(HTTPStatus.CONFLICT, str(error)) from None
        try:
            await files.put(place, file)
        except BaseException:  # half an upload is none
            await store.delete_document(me.login, made.id)
            raise
    if not await store.has_document(me.login, made.id):
        # Somebody has deleted it while its file was still on the way.
        await files.delete(place)
        raise _not_there()
    await _enqueue(queue, made.id)
    return made


@router.get("/documents/{document}")
async def one_document(
    document: UUID, me: Me, store: Here, at: Annotated[int | None, Query(ge=0, le=100_000)] = None
) -> OpenDocument:
    first, last = (0, 100_000) if at is None else (at - AROUND, at + AROUND)
    found = await store.text(me.login, document, first, last)
    if found is None:
        raise _not_there()
    return found


@router.delete("/documents/{document}", status_code=HTTPStatus.NO_CONTENT)
async def delete_document(document: UUID, me: Me, store: Here, files: Shelf) -> None:
    if not await store.delete_document(me.login, document):
        raise _not_there()
    await empty_trash(store, files)


# ---------------------------------------------------------------- the queue calls
@work.post(
    "/work/{document}",
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(_our_queue)],
)
async def read_document(document: UUID, store: Here, files: Shelf, services: Outside) -> None:
    """Any reply but this one, and the queue calls again."""
    await Reader(store, files, services, get_settings().embedding_model).read(document)
