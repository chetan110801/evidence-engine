"""The addresses for your own documents. Each of them needs a login token.

GET, POST            /v1/projects         my projects, a new one
GET, PATCH, DELETE   /v1/projects/{id}    one of them

If something can't be done, the reply is `{"detail": "..."}` with one word, and the page has a
sentence for each. Somebody else's project and one that doesn't exist get the same reply.
"""

import logging
import unicodedata
import uuid
from collections.abc import Callable, Coroutine
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import AfterValidator, BaseModel, Field

from evidence_engine.documents.login import LoginDownError, NotLoggedInError, Person
from evidence_engine.documents.store import Project, Store, StoreDownError
from evidence_engine.logs import request_id

log = logging.getLogger(__name__)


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
            except (StoreDownError, LoginDownError) as error:
                why = f"{type(error).__name__}: {error}"
                log.warning("projects can't be reached", extra={"why": why})
                return JSONResponse({"detail": "projects_down"}, HTTPStatus.SERVICE_UNAVAILABLE)
            except Exception:
                log.exception("the request broke")
                return JSONResponse({"detail": "broken"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        return safely


router = APIRouter(prefix="/v1", route_class=_Route)


async def _who(request: Request) -> Person:
    """Only the token says who somebody is. No address and no field of a form ever does."""
    kind, _, token = request.headers.get("authorization", "").partition(" ")
    try:
        if kind.lower() != "bearer":
            raise NotLoggedInError("no token")
        return await request.app.state.login.who(token)
    except NotLoggedInError:
        bearer = {"WWW-Authenticate": "Bearer"}
        raise HTTPException(HTTPStatus.UNAUTHORIZED, "log_in", bearer) from None


def _store(request: Request) -> Store:
    return request.app.state.store


Me = Annotated[Person, Depends(_who)]
Here = Annotated[Store, Depends(_store)]


def _one_line(text: str) -> str:
    """A name without line breaks and double blanks. What a database can't keep is refused."""
    text = " ".join(text.split())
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
async def one_project(project: UUID, me: Me, store: Here) -> Project:
    found = await store.project(me.login, project)
    if found is None:
        raise _not_there()
    return found


@router.patch("/projects/{project}")
async def rename_project(project: UUID, given: Named, me: Me, store: Here) -> Project:
    renamed = await store.rename_project(me.login, project, given.name)
    if renamed is None:
        raise _not_there()
    return renamed


@router.delete("/projects/{project}", status_code=HTTPStatus.NO_CONTENT)
async def delete_project(project: UUID, me: Me, store: Here) -> None:
    if not await store.delete_project(me.login, project):
        raise _not_there()
