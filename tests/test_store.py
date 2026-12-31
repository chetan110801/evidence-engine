"""The wall between people, with a real Postgres: what somebody else owns doesn't exist for me.

Two things keep people apart, and each has to be enough alone: the filter in every query, and the
rules of the database. So each is tested without the other.
"""

import ast
import asyncio
import hashlib
import re
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import errors

from evals import laptop
from evidence_engine.documents import store as module
from evidence_engine.documents.store import RefusedError, Store, StoreBrokenError, StoreDownError
from tests.fakes import MODEL


def asked(url, work, wait=2.0):
    async def go():
        async with Store(url, wait=wait) as store:
            return await work(store)

    return asyncio.run(go())


@pytest.fixture
def app(database):
    return laptop.APP.format(database)


@pytest.fixture
def owner(database):
    return laptop.OWNER.format(database)


@pytest.fixture
def people():
    """Two accounts that no other test knows."""
    return f"ada-{uuid4()}", f"bob-{uuid4()}"


async def add(store, who, project, text="Ada's secret text"):
    """A document that has been read, as the queue leaves it behind."""
    fingerprint = hashlib.sha256(text.encode()).digest()
    made, _ = await store.new_document(who, project, "secret.txt", "text", len(text), fingerprint)
    job = await store.begin_reading(made.id)
    passages = [{"page": None, "heading": "", "text": text, "marks": []}]
    assert await store.finish_reading(job, 1, 0, passages) == "ready"
    await store.keep_embeddings(made.id, MODEL, {0: [1.0, 2.0]})
    return made.id


async def bob_tries_everything(store, ada, bob):
    secret = await store.new_project(ada, "Ada's secret")
    own = await store.new_project(bob, "Bob's own")
    document = await add(store, ada, secret.id)
    assert await store.projects(bob) == [own]
    assert await store.project(bob, secret.id, MODEL) is None
    assert await store.rename_project(bob, secret.id, "Bob was here") is None
    assert await store.delete_project(bob, secret.id) is False
    with pytest.raises(RefusedError, match="not_there"):
        await store.new_document(bob, secret.id, "a gift.txt", "text", 1, bytes(32))
    assert await store.has_document(bob, document) is False
    assert await store.delete_document(bob, document) is False
    assert await store.has_project(bob, secret.id) is False
    assert await store.text(bob, document, 0, 9) is None
    question = ("Ada's secret text", [1.0, 2.0], MODEL, 30)
    assert await store.find(bob, secret.id, *question) == []
    assert await store.find(bob, own.id, *question) == []
    # And Ada can do all of it.
    assert await store.has_project(ada, secret.id) is True
    assert (await store.text(ada, document, 0, 9)).pieces[0].text == "Ada's secret text"
    assert [one.text for one in await store.find(ada, secret.id, *question)] == [
        "Ada's secret text"
    ]
    [seen] = await store.projects(ada)
    assert (seen.name, seen.documents) == ("Ada's secret", 1)
    opened, _ = await store.project(ada, secret.id, MODEL)
    assert [one.id for one in opened.documents] == [document]
    return secret, document


def test_a_second_account_sees_nothing_of_the_first(app, people):
    asked(app, lambda store: bob_tries_everything(store, *people))


def test_the_filter_in_each_query_is_enough_alone(owner, people):
    """The owner of the tables looks past the database's rules. So here, only the filter holds."""
    asked(owner, lambda store: bob_tries_everything(store, *people))


def test_each_query_names_the_owner_for_each_table_it_touches():
    """Also one that comes next year. In some, it can't make a difference today, because another
    query has looked before. Nobody should have to find out in which."""
    code = ast.walk(ast.parse(Path(module.__file__).read_text(encoding="utf-8")))
    texts = [n.value for n in code if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    queries = [text for text in texts if re.match("(select|insert|update|delete|with) ", text)]
    tables = r"\b(?:from|into|update|join) (?:project|document|passage)\b"
    touched = {query: len(re.findall(tables, query)) for query in queries}
    assert sum(touched.values()) >= 30
    assert [query for query, times in touched.items() if query.count("me()") < times] == []


def test_the_rules_of_the_database_are_enough_alone(app, owner, people):
    """Queries as somebody writes them who has forgotten the filter."""
    ada, bob = people

    async def adas(store):
        secret = await store.new_project(ada, "Ada's secret")
        return secret.id, await add(store, ada, secret.id)

    project, document = asked(app, adas)
    with psycopg.connect(app) as db:
        db.execute("select enter(%s)", [bob])
        assert db.execute("select * from project").fetchall() == []
        assert db.execute("select * from document").fetchall() == []
        assert db.execute("select * from passage").fetchall() == []
        assert db.execute("update project set name = 'Bob was here'").rowcount == 0
        assert db.execute("update document set pages = 7").rowcount == 0
        assert db.execute("update passage set model = null, embedding = null").rowcount == 0
        assert db.execute("delete from passage").rowcount == 0
        assert db.execute("delete from document").rowcount == 0
        assert db.execute("delete from project").rowcount == 0
    with psycopg.connect(owner) as db:
        [(account,)] = db.execute("select owner from project where id = %s", [project]).fetchall()
    # In Ada's name, and in his own: the second one is the gap that a rule for each table leaves.
    new = "insert into document (owner, project, name, kind, bytes, fingerprint) values"
    gifts = [
        ("insert into project (owner, name) values (%s, 'a gift')", [account]),
        (f"{new} (%s, %s, 'a gift', 'pdf', 1, sha256('a'))", [account, project]),
        (f"{new} (me(), %s, 'a gift', 'pdf', 1, sha256('a'))", [project]),
        ("insert into passage values (%s, %s, 1, 1, '', 'a gift', '[]')", [account, document]),
        ("insert into passage values (me(), %s, 1, 1, '', 'a gift', '[]')", [document]),
    ]
    for query, values in gifts:
        with psycopg.connect(app) as db:
            db.execute("select enter(%s)", [bob])
            with pytest.raises((errors.InsufficientPrivilege, errors.ForeignKeyViolation)):
                db.execute(query, values)  # ty: ignore[invalid-argument-type]
    [there] = asked(app, lambda store: store.projects(ada))
    assert (there.name, there.documents) == ("Ada's secret", 1)


def test_whoever_reads_a_document_acts_for_its_owner_alone(app, people):
    ada, _ = people

    async def both(store):
        return [
            await add(store, who, (await store.new_project(who, who)).id, f"of {who}")
            for who in people
        ]

    of_ada, _ = asked(app, both)
    with psycopg.connect(app) as db:
        db.execute("select enter_for(%s)", [of_ada])
        assert db.execute("select name from project").fetchall() == [(ada,)]
        assert db.execute("select text from passage").fetchall() == [(f"of {ada}",)]
        db.execute("select enter_for(%s)", [uuid4()])  # a document that has gone: nobody's
        assert db.execute("select me()").fetchone() == (None,)
        assert db.execute("select * from project").fetchall() == []


def test_before_somebody_has_said_who_they_are_there_is_nothing(app, people):
    asked(app, lambda store: store.new_project(people[0], "Ada's secret"))
    with psycopg.connect(app) as db:
        assert db.execute("select me()").fetchone() == (None,)
        assert db.execute("select * from project").fetchall() == []
        db.execute("select enter(%s)", [people[0]])
        assert len(db.execute("select * from project").fetchall()) == 1
        db.commit()  # the next one who gets this connection is a stranger again
        assert db.execute("select me()").fetchone() == (None,)
        assert db.execute("select * from project").fetchall() == []
    with psycopg.connect(app) as db, pytest.raises(errors.InsufficientPrivilege):
        db.execute("insert into project (owner, name) values (gen_random_uuid(), 'nobody')")
    with psycopg.connect(app) as db, pytest.raises(errors.CheckViolation):
        db.execute("select enter('')")  # nobody is nobody


@pytest.mark.parametrize(
    "attempt",
    [
        "alter table project disable row level security",
        "drop policy mine on project",
        "create policy everybody on project using (true)",
        "set role postgres",
        "select * from account",
        "select * from migration",
        "update project set owner = me()",
        "update document set owner = me()",
        "update document set project = null",
        "update passage set text = 'something else'",
        "select * from trash",
        "drop trigger thrown_away on document",
        "create table mine (x int)",
        "create or replace function me() returns uuid language sql return null::uuid",
        "set row_security = off; select * from project",
    ],
)
def test_the_app_cant_take_the_wall_down(app, people, attempt):
    asked(app, lambda store: store.new_project(people[0], "Ada's secret"))
    with psycopg.connect(app) as db, pytest.raises(errors.InsufficientPrivilege):
        db.execute(attempt)


@pytest.mark.parametrize(
    "attempt",
    [
        "update document set state = 'failed'",  # and nobody could say why
        "update document set problem = 'damaged'",  # and yet it's ready
        "update document set state = 'eaten'",
        "update document set state = 'failed', problem = 'Words of the file'",
    ],
)
def test_what_has_become_of_a_document_always_fits_together(app, people, attempt):
    async def ready(store):
        await add(store, people[0], (await store.new_project(people[0], "My flat")).id)

    asked(app, ready)
    with psycopg.connect(app) as db:
        db.execute("select enter(%s)", [people[0]])
        with pytest.raises(errors.CheckViolation):
            db.execute(attempt)


def test_every_table_has_a_rule(owner):
    """Also one that comes next year. The only ones without a rule are those that the app can't
    open at all."""
    with psycopg.connect(owner) as db:
        tables = db.execute(
            """select relname, relrowsecurity,
                      exists (select from pg_policy where polrelid = pg_class.oid),
                      has_table_privilege('app', oid, 'select, insert, update, delete')
                 or   has_any_column_privilege('app', oid, 'select, insert, update')
               from pg_class
               where relnamespace = 'public'::regnamespace and relkind in ('r', 'p')"""
        ).fetchall()
        rights = "select rolsuper, rolbypassrls, rolcreaterole, rolcreatedb from pg_roles"
        role = db.execute(f"{rights} where rolname = 'app'").fetchone()
        owned = db.execute(
            "select count(*) from pg_class where pg_get_userbyid(relowner) = 'app'"
        ).fetchone()
    assert {name for name, *_, opens in tables if not opens} == {"account", "migration", "trash"}
    assert [name for name, on, rule, opens in tables if opens and not (on and rule)] == []
    assert [name for name, on, *_ in tables if not on] == ["migration"]  # it knows nobody
    assert len(tables) >= 6
    assert role == (False, False, False, False)
    assert owned == (0,)


def test_every_function_is_closed_to_strangers(owner):
    """Whoever has another role in the database may call none of ours. And one that has the rights
    of the owner says itself where it looks: otherwise it could be led to another "account"."""
    with psycopg.connect(owner) as db:
        functions = db.execute(
            """select proname, prosecdef, proconfig,
                      has_function_privilege('public', oid, 'execute')
               from pg_proc
               where pronamespace = 'public'::regnamespace
                 and oid not in (select objid from pg_depend where deptype = 'e')"""
        ).fetchall()
    assert {name for name, *_ in functions} >= {"me", "enter"}
    assert [name for name, *_, strangers in functions if strangers] == []
    fixed = ['search_path=""']
    assert [name for name, as_owner, where, _ in functions if as_owner and where != fixed] == []


def test_two_first_visits_at_the_same_moment_make_one_account(app, owner, people):
    """The second one comes while the first is still under way, and has to wait for it."""
    enter, me = "select enter(%s)", "select me()"
    with psycopg.connect(app) as first, psycopg.connect(app) as second, ThreadPoolExecutor() as go:
        first.execute(enter, [people[0]])
        waits = go.submit(second.execute, enter, [people[0]])
        with psycopg.connect(owner, autocommit=True) as db:
            locked = "select count(*) from pg_locks where not granted and pid = %s"
            while db.execute(locked, [second.info.backend_pid]).fetchone() == (0,):
                assert not waits.done()
        account = first.execute(me).fetchone()
        first.commit()
        waits.result(timeout=5)
        assert second.execute(me).fetchone() == account != (None,)


def test_ten_new_projects_at_the_same_moment_are_three(app, people):
    async def rush(store):
        await store.projects(people[0])  # a first visit would make all the others wait by itself
        made = await asyncio.gather(*[store.new_project(people[0], f"No. {n}") for n in range(10)])
        other = await store.new_project(people[1], "Bob isn't kept from anything")
        return [one for one in made if one], await store.projects(people[0]), other

    made, there, other = asked(app, rush)
    assert len(made) == 3
    assert {one.id for one in there} == {one.id for one in made}
    assert other is not None


def test_a_project_changes_and_goes(app, people):
    ada, _ = people

    async def life(store):
        first, second = (
            await store.new_project(ada, "First"),
            await store.new_project(ada, "Second"),
        )
        assert [p.name for p in await store.projects(ada)] == ["Second", "First"]
        renamed = await store.rename_project(ada, first.id, "'); drop table project; --")
        assert (renamed.id, renamed.since) == (first.id, first.since)
        assert renamed.changed > first.changed
        assert [p.name for p in await store.projects(ada)] == [renamed.name, "Second"]
        assert await store.delete_project(ada, second.id) is True
        assert await store.delete_project(ada, second.id) is False
        assert await store.project(ada, second.id, MODEL) is None
        [there] = await store.projects(ada)
        assert there == renamed

    asked(app, life)


def test_a_database_that_is_down(app):
    nowhere = app.replace(":15432", ":1")
    with pytest.raises(StoreDownError, match="PoolTimeout"):
        asked(nowhere, lambda store: store.projects("ada"), wait=0.2)


def test_a_connection_that_died_in_its_sleep_isnt_noticed_by_anybody(app, owner, people):
    async def go(store):
        await store.new_project(people[0], "Still here")
        with psycopg.connect(owner) as db:
            ended = db.execute(
                """select pg_terminate_backend(pid) from pg_stat_activity
                   where usename = 'app' and datname = current_database()"""
            ).fetchall()
        assert ended
        return await store.projects(people[0])

    assert [p.name for p in asked(app, go)] == ["Still here"]


def test_no_query_takes_for_ever(app, people):
    async def limit(store):
        async with store._of(people[0]) as mine:
            return await (await mine.connection.execute("show statement_timeout")).fetchone()

    assert asked(app, limit) == ("10s",)


def test_a_store_that_nobody_uses_lets_the_database_sleep(app, owner, people):
    """Neon counts the hours in which the database is awake, and one open connection is enough."""
    name = f"idle-{uuid4()}"

    def open_now():
        with psycopg.connect(owner) as db:
            query = "select count(*) from pg_stat_activity where application_name = %s"
            [(many,)] = db.execute(query, [name]).fetchall()
        return many

    async def go():
        async with Store(f"{app}?application_name={name}", idle=0.2) as store:
            await asyncio.sleep(0.2)
            seen = [open_now()]
            await store.projects(people[0])
            seen.append(open_now())
            for _ in range(50):
                if open_now():
                    await asyncio.sleep(0.1)
            return [*seen, open_now()]

    assert asyncio.run(go()) == [0, 1, 0]


def test_what_the_database_complains_about_doesnt_say_what_somebody_wrote(app, owner, people):
    """Behind the wall, Postgres itself leaves the words out. So here it's the owner who asks."""
    private = "a very private name " * 9
    with pytest.raises(StoreBrokenError) as broken:
        asked(owner, lambda store: store.new_project(people[0], private))
    assert str(broken.value) == "CheckViolation: project_name_check"
    in_the_log = "".join(traceback.format_exception(broken.value))  # with whatever caused it
    assert "CheckViolation" in in_the_log
    assert "a very private name" not in in_the_log
    assert asked(app, lambda store: store.projects(people[0])) == []
