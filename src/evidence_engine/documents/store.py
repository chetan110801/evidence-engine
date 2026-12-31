"""Your projects and documents in the database. Every query of the app stands in this file, and
nowhere else.

Three rules hold for each of them:
1. It runs in a transaction that has told the database who is asking (_of).
2. It says itself whose rows it wants: "owner = me()". The database's own wall comes on top
   (tables/). If somebody forgets one of the two, the other still holds.
3. Values never become a part of the query's text. They travel beside it.
"""

import json
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Literal, LiteralString, Self
from uuid import UUID

import psycopg
from psycopg import AsyncConnection
from psycopg.rows import class_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel

MOST_PROJECTS = 3  # for one account
MOST_DOCUMENTS = 20  # in one project
MOST_BYTES = 100_000_000  # of all files of one account
MOST_PAGES = 1000  # of all documents of one account
MOST_TRIES = 3  # to read a document
LOST_AFTER = 300  # seconds. A reading that began longer ago has died: none may take so long
# How much the first places of a list count more than the later ones, when two lists are joined. 60
# is the number from the paper that proposed this (Cormack and others, 2009), and most still use it.
RANKS = 60


class StoreDownError(Exception):
    """The database can't be reached, or takes too long."""


class StoreBrokenError(Exception):
    """The database has refused a query: a bug of ours. It says which rule was broken, but not with
    what: the message of the database would bring the person's own words into our log."""


class RefusedError(Exception):
    """This document can't be added. One word says why."""


class BusyError(Exception):
    """Somebody else is reading this document right now."""


class _Row(BaseModel):
    id: UUID
    name: str
    since: datetime
    changed: datetime


class Project(_Row):
    documents: int  # so many are in it


class Document(BaseModel):
    id: UUID
    name: str
    kind: Literal["pdf", "word", "text"]
    state: Literal["waiting", "reading", "ready", "failed"]
    problem: str | None  # why it failed, in one word
    pages: int
    pictures: int  # so many of its pages are pictures: nobody can ask about those
    since: datetime


class OpenProject(_Row):
    documents: list[Document]


class Passage(BaseModel):
    """A piece of a document, as the search and the models see it."""

    document: UUID
    name: str  # of its document
    place: int  # in its document, counted from 0
    page: int | None
    heading: str
    text: str
    marks: list[tuple[int, str, int]] = []  # what is where in the text: reading/cut.py
    by_words: int | None = None  # its rank in each of the two searches, counted from 1
    by_meaning: int | None = None

    @property
    def whole(self) -> str:
        """With what it belongs to. "The tenant pays for a new one" alone doesn't say: a new lock,
        after a lost key."""
        return "\n".join(filter(None, (self.name, self.heading, self.text)))


class Piece(BaseModel):
    """A passage as the page shows it."""

    place: int
    page: int | None
    heading: str
    text: str
    marks: list[tuple[int, str, int]]  # what is where in the text: reading/cut.py


class OpenDocument(BaseModel):
    """The text of a document, or a part of it. All its pieces, one after the other, are the
    whole."""

    id: UUID
    name: str
    kind: Literal["pdf", "word", "text"]
    pages: int
    length: int  # so many pieces it has
    pieces: list[Piece] = []


class Job(BaseModel):
    """A document that somebody has begun to read."""

    document: UUID
    file: str  # its name in the store of the files
    kind: str
    bytes: int
    tries: int  # which try this is. A later one leaves this one without rights
    pages_left: int  # so many may it have


class Store:
    def __init__(self, url: str, wait: float = 5.0, idle: float = 60.0) -> None:
        """How many seconds to wait for a connection, and to keep one that nobody uses."""
        self._pool = AsyncConnectionPool(
            url,
            open=False,
            min_size=0,  # a connection that nobody needs may keep the database from sleeping
            max_size=10,
            max_idle=idle,
            timeout=wait,
            check=AsyncConnectionPool.check_connection,  # one may have died in its sleep
            kwargs={"connect_timeout": 5, "options": "-c statement_timeout=10s"},
        )

    async def __aenter__(self) -> Self:
        await self._pool.open()  # connects to nothing yet
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._pool.close()

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[AsyncConnection]:
        """All of it or nothing. Whatever fails in it leaves nothing behind."""
        try:
            async with self._pool.connection() as db:
                yield db
        except psycopg.OperationalError as error:
            raise StoreDownError(type(error).__name__) from None
        except psycopg.Error as error:
            rule = error.diag.constraint_name or error.diag.table_name
            raise StoreBrokenError(f"{type(error).__name__}: {rule}") from None

    @asynccontextmanager
    async def _of(self, login: str) -> AsyncGenerator[AsyncConnection]:
        """One transaction for one person."""
        async with self._transaction() as db:
            await db.execute("select enter(%s)", [login])
            yield db

    @asynccontextmanager
    async def _for_owner_of(self, document: UUID) -> AsyncGenerator[AsyncConnection]:
        """The same for whoever reads a document while its owner is away."""
        async with self._transaction() as db:
            await db.execute("select enter_for(%s)", [document])
            yield db

    # ------------------------------------------------------------ projects
    async def projects(self, login: str) -> list[Project]:
        """The one that changed last stands first."""
        async with self._of(login) as db:
            return await _all(
                db,
                Project,
                """select id, name, since, changed,
                     (select count(*) from document d
                      where d.project = project.id and d.owner = me()) as documents
                   from project where owner = me() order by changed desc, id""",
            )

    async def new_project(self, login: str, name: str) -> Project | None:
        """None if there are as many as an account may have."""
        async with self._of(login) as db:
            await _one_at_a_time(db)
            made = await _all(
                db,
                Project,
                """insert into project (owner, name)
                   select me(), %s where (select count(*) from project where owner = me()) < %s
                   returning id, name, since, changed, 0 as documents""",
                [name, MOST_PROJECTS],
            )
        return made[0] if made else None

    async def has_project(self, login: str, project: UUID) -> bool:
        async with self._of(login) as db:
            found = await db.execute(
                "select 1 from project where id = %s and owner = me()", [project]
            )
            return found.rowcount == 1

    async def project(
        self, login: str, project: UUID, model: str
    ) -> tuple[OpenProject, list[UUID]] | None:
        """One of them with its documents, and which of these have waited too long: somebody has to
        put them into the queue once more. None if there is no such project, or if it belongs to
        somebody else. Nobody learns which.

        `model` makes the embeddings today. A document is "ready" for its owner when each of its
        passages has one from this model. After a change of the model, that takes a moment again."""
        async with self._of(login) as db:
            found = await _all(
                db,
                _Row,
                "select id, name, since, changed from project where id = %s and owner = me()",
                [project],
            )
            if not found:
                return None
            forgotten = await db.execute(
                """update document set changed = now(),
                     state = case when state = 'ready' then state else 'waiting' end
                   where project = %s and owner = me() and state <> 'failed'
                     and changed < now() - make_interval(secs => %s)
                     and (state <> 'ready' or exists (
                       select 1 from passage where passage.document = document.id
                         and passage.owner = me() and model is distinct from %s))
                   returning id""",
                [project, LOST_AFTER, model],
            )
            again = [document for (document,) in await forgotten.fetchall()]
            documents = await _all(
                db,
                Document,
                """select id, name, kind, problem, pages, pictures, since,
                     case when state = 'ready' and exists (
                       select 1 from passage where passage.document = document.id
                         and passage.owner = me() and model is distinct from %s)
                       then 'reading' else state end as state
                   from document where project = %s and owner = me() order by since, id""",
                [model, project],
            )
        return OpenProject(**dict(found[0]), documents=documents), again

    async def rename_project(self, login: str, project: UUID, name: str) -> Project | None:
        async with self._of(login) as db:
            renamed = await _all(
                db,
                Project,
                """update project set name = %s, changed = now()
                   where id = %s and owner = me()
                   returning id, name, since, changed,
                     (select count(*) from document d
                      where d.project = project.id and d.owner = me()) as documents""",
                [name, project],
            )
        return renamed[0] if renamed else None

    async def delete_project(self, login: str, project: UUID) -> bool:
        async with self._of(login) as db:
            gone = await db.execute("delete from project where id = %s and owner = me()", [project])
            return gone.rowcount == 1

    # ------------------------------------------------------------ documents
    async def new_document(
        self, login: str, project: UUID, name: str, kind: str, size: int, fingerprint: bytes
    ) -> tuple[Document, str]:
        """Its row, and the name under which its file has to be stored. RefusedError says why not.
        The file comes after the row: a row without a file says that something is missing. Nobody
        would ever find a file without a row."""
        async with self._of(login) as db:
            await _one_at_a_time(db)
            there = await db.execute(
                "update project set changed = now() where id = %s and owner = me()", [project]
            )
            if there.rowcount == 0:
                raise RefusedError("not_there")
            await db.execute(  # one that failed gives way to its next try
                """delete from document where project = %s and owner = me()
                   and fingerprint = %s and state = 'failed'""",
                [project, fingerprint],
            )
            counted = await db.execute(
                """select count(*) filter (where project = %(project)s and fingerprint = %(print)s),
                          count(*) filter (where project = %(project)s), coalesce(sum(bytes), 0)
                   from document where owner = me()""",
                {"project": project, "print": fingerprint},
            )
            [(same, many, room)] = await counted.fetchall()
            if same:
                raise RefusedError("already_there")
            if many >= MOST_DOCUMENTS:
                raise RefusedError("too_many_documents")
            if room + size > MOST_BYTES:
                raise RefusedError("no_room")
            [made] = await _all(
                db,
                Document,
                """insert into document (owner, project, name, kind, bytes, fingerprint)
                   values (me(), %s, %s, %s, %s, %s)
                   returning id, name, kind, state, problem, pages, pictures, since""",
                [project, name, kind, size, fingerprint],
            )
            [(owner,)] = await (await db.execute("select me()")).fetchall()
        return made, f"{owner}/{made.id}"

    async def has_document(self, login: str, document: UUID) -> bool:
        async with self._of(login) as db:
            found = await db.execute(
                "select 1 from document where id = %s and owner = me()", [document]
            )
            return found.rowcount == 1

    async def text(self, login: str, document: UUID, first: int, last: int) -> OpenDocument | None:
        """The pieces from the first to the last of these places, as far as they exist."""
        async with self._of(login) as db:
            found = await _all(
                db,
                OpenDocument,
                """select id, name, kind, pages,
                     (select count(*) from passage
                      where passage.document = document.id and passage.owner = me()) as length
                   from document where id = %s and owner = me()""",
                [document],
            )
            if not found:
                return None
            pieces = await _all(
                db,
                Piece,
                """select place, page, heading, text, marks from passage
                   where document = %s and owner = me() and place between %s and %s
                   order by place""",
                [document, first, last],
            )
        return found[0].model_copy(update={"pieces": pieces})

    async def delete_document(self, login: str, document: UUID) -> bool:
        """Its passages go with it, and the name of its file into the trash (tables/)."""
        async with self._of(login) as db:
            gone = await db.execute(
                "delete from document where id = %s and owner = me() returning project", [document]
            )
            row = await gone.fetchone()
            if row is None:
                return False
            await db.execute(
                "update project set changed = now() where id = %s and owner = me()", [*row]
            )
        return True

    # ------------------------------------------------------------ reading them
    async def begin_reading(self, document: UUID) -> Job | None:
        """None: there's nothing to do any more. BusyError: come back later."""
        async with self._for_owner_of(document) as db:
            found = await db.execute(
                """select state, tries, changed < now() - make_interval(secs => %s)
                   from document where id = %s and owner = me() for update""",
                [LOST_AFTER, document],
            )
            row = await found.fetchone()
            if row is None or row[0] in ("ready", "failed"):
                return None
            state, tries, lost = row
            if state == "reading" and not lost:
                raise BusyError
            if tries >= MOST_TRIES:  # each time, the whole program ended before it was done
                await db.execute(
                    """update document set state = 'failed', problem = 'too_hard', changed = now()
                       where id = %s and owner = me()""",
                    [document],
                )
                return None
            [job] = await _all(
                db,
                Job,
                """update document set state = 'reading', tries = tries + 1, changed = now()
                   where id = %s and owner = me()
                   returning id as document, owner || '/' || id as file, kind, bytes, tries, %s - (
                     select coalesce(sum(pages), 0) from document
                     where owner = me() and state = 'ready') as pages_left""",
                [document, MOST_PAGES],
            )
        return job

    async def finish_reading(
        self, job: Job, pages: int, pictures: int, passages: Sequence[dict[str, Any]]
    ) -> str:
        """All passages at once, or none: nobody ever asks a document that is half there. Returns
        what has become of it. "gone": its owner has deleted it meanwhile, or somebody else has
        begun after us and finishes it."""
        async with self._for_owner_of(job.document) as db:
            await _one_at_a_time(db)  # two documents could both fit, but not together
            counted = await db.execute(
                """select coalesce(sum(pages), 0) from document
                   where owner = me() and state = 'ready'"""
            )
            [(so_far,)] = await counted.fetchall()
            if so_far + pages > MOST_PAGES:
                return await _end(db, job, "failed", "too_many_pages")
            state = await _end(db, job, "ready", None, pages, pictures)
            if state == "ready":
                columns = [
                    [p["page"] for p in passages],
                    [p["heading"] for p in passages],
                    [p["text"] for p in passages],
                    [json.dumps(p["marks"]) for p in passages],
                ]
                await db.execute(
                    """insert into passage (owner, document, place, page, heading, text, marks)
                       select me(), %s, place - 1, page, heading, text, marks::jsonb
                       from unnest(%s::int[], %s::text[], %s::text[], %s::text[])
                         with ordinality as given (page, heading, text, marks, place)""",
                    [job.document, *columns],
                )
        return state

    async def fail_reading(self, job: Job, problem: str) -> str:
        async with self._for_owner_of(job.document) as db:
            return await _end(db, job, "failed", problem)

    async def put_back(self, job: Job) -> None:
        """We couldn't even try, because something of ours is down. That's no try of the file."""
        async with self._for_owner_of(job.document) as db:
            await db.execute(
                """update document set state = 'waiting', tries = tries - 1, changed = now()
                   where id = %s and owner = me() and state = 'reading' and tries = %s""",
                [job.document, job.tries],
            )

    # ------------------------------------------------------------ finding a passage
    async def without_embedding(self, document: UUID, model: str) -> list[Passage]:
        """The passages of a document that has been read, and of which the search doesn't know the
        meaning yet: they have no numbers, or some of another model."""
        async with self._for_owner_of(document) as db:
            return await _all(
                db,
                Passage,
                """select passage.document, name, place, page, heading, text
                   from passage join document
                     on document.id = passage.document and document.owner = me()
                   where passage.document = %s and passage.owner = me()
                     and model is distinct from %s
                   order by place""",
                [document, model],
            )

    async def keep_embeddings(
        self, document: UUID, model: str, embeddings: Mapping[int, Sequence[float]]
    ) -> None:
        """For each place its numbers. If somebody has deleted the document, there's nobody left to
        give them to."""
        async with self._for_owner_of(document) as db:
            await db.execute(
                """update passage set model = %s, embedding = given.numbers::halfvec
                   from unnest(%s::int[], %s::text[]) as given (place, numbers)
                   where document = %s and owner = me() and passage.place = given.place""",
                [model, [*embeddings], [json.dumps(n) for n in embeddings.values()], document],
            )

    async def find(
        self,
        login: str,
        project: UUID,
        question: str,
        embedding: Sequence[float],
        model: str,
        most: int,
    ) -> list[Passage]:
        """The passages of a project that fit a question best. Two searches look at all of them: one
        for any of its words, the other for its meaning. What stands high in one list, or in both,
        comes first. Of two that are equal, it's the one whose meaning is closer."""
        async with self._of(login) as db:
            return await _all(
                db,
                Passage,
                """with asked as (
                     select string_agg(quote_literal(lexeme), ' | ')::tsquery as words
                     from unnest(to_tsvector('english', %(question)s))
                   ), mine as (
                     select passage.*, document.name
                     from passage join document
                       on document.id = passage.document and document.owner = me()
                     where project = %(project)s and passage.owner = me()
                   ), by_words as (
                     select document, place, row_number() over (
                       order by ts_rank(mine.words, asked.words) desc, document, place) as rank
                     from mine, asked where mine.words @@ asked.words order by rank limit %(most)s
                   ), by_meaning as (
                     select document, place, row_number() over (
                       order by embedding <=> %(embedding)s::halfvec, document, place) as rank
                     from mine where model = %(model)s order by rank limit %(most)s
                   )
                   select document, name, place, page, heading, text, marks,
                     by_words.rank as by_words, by_meaning.rank as by_meaning
                   from by_words full join by_meaning using (document, place)
                     join mine using (document, place)
                   order by coalesce(1.0 / (%(ranks)s + by_words.rank), 0)
                     + coalesce(1.0 / (%(ranks)s + by_meaning.rank), 0) desc,
                     by_meaning.rank, document, place
                   limit %(most)s""",
                {
                    "question": question,
                    "project": project,
                    "embedding": json.dumps(embedding),
                    "model": model,
                    "most": most,
                    "ranks": RANKS,
                },
            )

    # ------------------------------------------------------------ files that have to go
    async def trash(self, most: int = 100) -> list[str]:
        async with self._transaction() as db:
            names = await db.execute("select waiting_in_trash(%s)", [most])
            return [name for (name,) in await names.fetchall()]

    async def out_of_trash(self, files: list[str]) -> None:
        async with self._transaction() as db:
            await db.execute("select out_of_trash(%s)", [files])


async def _all[Row: BaseModel](
    db: AsyncConnection,
    kind: type[Row],
    query: LiteralString,
    values: Sequence[Any] | Mapping[str, Any] = (),
) -> list[Row]:
    async with db.cursor(row_factory=class_row(kind)) as cursor:
        await cursor.execute(query, values)
        return await cursor.fetchall()


async def _one_at_a_time(db: AsyncConnection) -> None:
    """For each account, until the end of the transaction. Otherwise ten requests at the same moment
    would all count two projects, and there would be twelve."""
    await db.execute("select pg_advisory_xact_lock(hashtextextended(me()::text, 0))")


async def _end(
    db: AsyncConnection,
    job: Job,
    state: LiteralString,
    problem: str | None,
    pages: int = 0,
    pictures: int = 0,
) -> str:
    """Only the last one who has begun may end it: `tries` counts them."""
    ended = await db.execute(
        """update document set state = %s, problem = %s, pages = %s, pictures = %s, changed = now()
           where id = %s and owner = me() and state = 'reading' and tries = %s""",
        [state, problem, pages, pictures, job.document, job.tries],
    )
    return state if ended.rowcount else "gone"
