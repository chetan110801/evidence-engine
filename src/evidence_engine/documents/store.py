"""Your projects in the database. Every query of the app stands in this file, and nowhere else.

Three rules hold for each of them:
1. It runs in a transaction that has told the database who is asking (_of).
2. It says itself whose rows it wants: "owner = me()". The database's own wall comes on top
   (tables/0001_projects.sql). If somebody forgets one of the two, the other still holds.
3. Values never become a part of the query's text. They travel beside it.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Self
from uuid import UUID

import psycopg
from psycopg import AsyncCursor
from psycopg.rows import class_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel

MOST_PROJECTS = 3  # for one account


class StoreDownError(Exception):
    """The database can't be reached, or takes too long."""


class StoreBrokenError(Exception):
    """The database has refused a query: a bug of ours. It says which rule was broken, but not with
    what: the message of the database would bring the person's own words into our log."""


class Project(BaseModel):
    id: UUID
    name: str
    since: datetime
    changed: datetime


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
    async def _of(self, login: str) -> AsyncGenerator[AsyncCursor[Project]]:
        """One transaction for one person. Whatever fails in it leaves nothing behind."""
        try:
            async with self._pool.connection() as connection:
                await connection.execute("select enter(%s)", [login])
                async with connection.cursor(row_factory=class_row(Project)) as cursor:
                    yield cursor
        except psycopg.OperationalError as error:
            raise StoreDownError(type(error).__name__) from None
        except psycopg.Error as error:
            rule = error.diag.constraint_name or error.diag.table_name
            raise StoreBrokenError(f"{type(error).__name__}: {rule}") from None

    async def projects(self, login: str) -> list[Project]:
        """The one that changed last stands first."""
        async with self._of(login) as mine:
            await mine.execute(
                """select id, name, since, changed from project
                   where owner = me() order by changed desc, id"""
            )
            return await mine.fetchall()

    async def new_project(self, login: str, name: str) -> Project | None:
        """None if there are as many as an account may have."""
        async with self._of(login) as mine:
            # One at a time for each account. Otherwise ten requests at the same moment would all
            # count two projects, and there would be twelve.
            await mine.execute("select pg_advisory_xact_lock(hashtextextended(me()::text, 0))")
            await mine.execute(
                """insert into project (owner, name)
                   select me(), %s where (select count(*) from project where owner = me()) < %s
                   returning id, name, since, changed""",
                [name, MOST_PROJECTS],
            )
            return await mine.fetchone()

    async def project(self, login: str, project: UUID) -> Project | None:
        """None if there is none, or if it belongs to somebody else. Nobody learns which."""
        async with self._of(login) as mine:
            await mine.execute(
                "select id, name, since, changed from project where id = %s and owner = me()",
                [project],
            )
            return await mine.fetchone()

    async def rename_project(self, login: str, project: UUID, name: str) -> Project | None:
        async with self._of(login) as mine:
            await mine.execute(
                """update project set name = %s, changed = now()
                   where id = %s and owner = me() returning id, name, since, changed""",
                [name, project],
            )
            return await mine.fetchone()

    async def delete_project(self, login: str, project: UUID) -> bool:
        async with self._of(login) as mine:
            await mine.execute("delete from project where id = %s and owner = me()", [project])
            return mine.rowcount == 1
