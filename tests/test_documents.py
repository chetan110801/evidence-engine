"""A file goes in, passages come out, and nobody else sees any of it. With a real database, and a
folder in place of Google's bucket."""

import asyncio
import json
import logging
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx2
import psycopg
import pytest
from starlette.requests import ClientDisconnect

from evals import laptop
from evals.stand_ins import StandIns
from evidence_engine.api import create_app
from evidence_engine.documents import api, reading, store, work
from evidence_engine.documents.google import GoogleDownError
from evidence_engine.documents.login import NotLoggedInError, Person
from evidence_engine.documents.store import BusyError, Store
from evidence_engine.documents.work import Reader
from evidence_engine.services.interface import RefusedError, ServiceError
from tests.fakes import MODEL, OwnFakes
from tests.files import a_locked_pdf, a_pdf, a_word_file, page, paragraph

RENT = "The rent is due on the third day of each month. Whoever pays later owes interest on it."
KEYS = "The tenant gets two keys. If one is lost, the tenant pays for a new lock."
LEASE = a_pdf(page("# 3. Rent", RENT), page("# 4. Keys", KEYS))


class Names:
    """The token is the name. Whose name begins with "new" hasn't opened our mail yet."""

    async def who(self, token):
        return Person(token, confirmed=not token.startswith("new"))


class AtOnce:
    """A queue that reads while the upload is still waiting for its reply."""

    def __init__(self, *for_reader):
        self.reader = Reader(*for_reader)

    async def add(self, document):
        await self.reader.read(document)


class Later:
    """A queue that only writes down what it should do."""

    def __init__(self, error=None):
        self.line, self.error = [], error

    async def add(self, document):
        if self.error:
            raise self.error
        self.line.append(document)


class Visitor:
    """Somebody with a browser."""

    def __init__(self, client, name):
        self.client, self.name = client, name

    async def __call__(self, method, address, **more):
        headers = {"Authorization": f"Bearer {self.name}"} | more.pop("headers", {})
        return await self.client.request(method, f"/v1{address}", headers=headers, **more)

    async def project(self, name="My flat"):
        return (await self("POST", "/projects", json={"name": name})).json()["id"]

    async def upload(self, project, file=LEASE, name="lease.pdf"):
        headers = {"X-File-Name": quote(name)}
        return await self("POST", f"/projects/{project}/documents", content=file, headers=headers)

    async def documents(self, project):
        return (await self("GET", f"/projects/{project}")).json()["documents"]

    async def ask(self, project, text):
        return await self("POST", f"/projects/{project}/ask", json={"text": text})


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "files"


@pytest.fixture
def run(database, folder):
    """Runs a story: `await story(ada, bob)`, two people whom no other test knows."""

    def go(story, queue=None, files=None, models=None):
        async def told():
            rows = Store(laptop.APP.format(database), wait=2)
            shelf = files or laptop.Folder(folder)
            asked = models or OwnFakes()
            line = queue or AtOnce(rows, shelf, asked, MODEL)
            app = create_app(asked, login=Names(), store=rows, files=shelf, queue=line)
            web = httpx2.ASGITransport(app=app)
            async with (
                app.router.lifespan_context(app),
                httpx2.AsyncClient(transport=web, base_url="http://test") as client,
            ):
                people = (Visitor(client, f"{name}-{uuid4()}") for name in ("ada", "bob"))
                return await story(*people)

        return asyncio.run(told())

    return go


@pytest.fixture
def rows(database):
    """What the owner of the tables sees: everything."""

    def ask(query, *values):
        with psycopg.connect(laptop.OWNER.format(database)) as db:
            asked = db.execute(query, values)
            return asked.fetchall() if asked.description else asked.rowcount

    return ask


LONG_AGO = "update document set changed = now() - interval '6 minutes' where id = %s"


def stored(folder):
    return [file for file in folder.rglob("*") if file.is_file()]


def passages(rows, document):
    query = "select text from passage where document = %s order by place"
    return [text for (text,) in rows(query, document)]


def test_a_file_from_its_upload_to_its_end(run, rows, folder):
    async def story(ada, _):
        project = await ada.project()
        # The dots of the "ü" as a sign of their own: that's how a Mac names a file.
        made = await ada.upload(project, name="Mietvertrag fu\u0308r  „Ada“.pdf")
        there = await ada.documents(project)
        [listed] = (await ada("GET", "/projects")).json()
        text = passages(rows, there[0]["id"])
        files = [file.read_bytes() for file in stored(folder)]
        gone = await ada("DELETE", f"/documents/{there[0]['id']}")
        twice = await ada("DELETE", f"/documents/{there[0]['id']}")
        return made, there, listed, text, files, gone, twice, await ada.documents(project)

    made, there, listed, text, files, gone, twice, after = run(story)
    assert made.status_code == 201
    assert set(made.json()) == {
        *("id", "name", "kind", "state", "problem", "pages", "pictures", "since")
    }
    assert there == [made.json() | {"state": "ready", "pages": 2}]
    assert there[0]["name"] == "Mietvertrag für „Ada“.pdf"
    assert listed["documents"] == 1
    assert text == [f"3. Rent\n\n{RENT}\n\n4. Keys\n\n{KEYS}"]
    assert files == [LEASE]
    assert (gone.status_code, twice.status_code, after) == (204, 404, [])
    # Nothing of it is left, anywhere.
    assert stored(folder) == []
    assert passages(rows, there[0]["id"]) == []
    assert rows("select * from trash where file like %s", f"%{there[0]['id']}") == []


def test_a_passage_keeps_its_place_and_its_marks(run, rows):
    async def story(ada, _):
        return (await ada.upload(await ada.project())).json()["id"]

    [(place, first, heading, marks, owner)] = rows(
        "select place, page, heading, marks, owner from passage where document = %s", run(story)
    )
    assert (place, first, heading) == (0, 1, "3. Rent")
    second = len(f"3. Rent\n\n{RENT}\n\n")
    assert marks == [[0, "heading", 1], [second, "page", 2], [second, "heading", 1]]
    assert isinstance(owner, UUID)


@pytest.mark.parametrize(
    ("file", "name", "kind", "problem"),
    [
        (a_word_file(paragraph("Rent", bold=True), paragraph(RENT)), "lease.docx", "word", None),
        (RENT.encode(), "lease.txt", "text", None),
        (a_pdf(pictures=3), "scan.pdf", "pdf", "no_text"),
        (a_locked_pdf(), "locked.pdf", "pdf", "locked"),
        (b"%PDF-1.7 half a fi", "half.pdf", "pdf", "damaged"),
    ],
)
def test_each_document_says_what_has_become_of_it(run, file, name, kind, problem):
    async def story(ada, _):
        project = await ada.project()
        made = await ada.upload(project, file, name)
        return made.status_code, await ada.documents(project)

    status, [document] = run(story)
    assert status == 201
    assert (document["kind"], document["problem"]) == (kind, problem)
    assert document["state"] == ("failed" if problem else "ready")


async def in_parts(file, size=1_000_000):
    """Without a word about its length, as a program could send it."""
    for at in range(0, len(file), size):
        yield file[at : at + size]


LARGE = b"%PDF-1.7" + bytes(20_000_000)


@pytest.mark.parametrize(
    ("who", "file", "headers", "status", "word"),
    [
        ("ada", LARGE, {}, 413, "too_big"),
        ("ada", in_parts(LARGE), {}, 413, "too_big"),
        ("ada", in_parts(LARGE), {"Content-Length": "5"}, 413, "too_big"),
        ("ada", b"\x89PNG\r\n\x1a\n\0\0\0", {}, 415, "wrong_kind"),
        ("ada", b"", {}, 422, "no_text"),
        ("ada", b"  \n ", {}, 422, "no_text"),
        ("ada", LEASE, {"X-File-Name": ""}, 422, "unreadable"),
        ("ada", LEASE, {"X-File-Name": "a%00b"}, 422, "unreadable"),
        ("ada", LEASE, {"X-File-Name": "%ff%fe"}, 422, "unreadable"),
        ("new", LEASE, {}, 403, "confirm_first"),
        ("", LEASE, {}, 401, "log_in"),
    ],
)
def test_what_doesnt_get_in(run, folder, monkeypatch, who, file, headers, status, word):
    real = Names.who

    async def known(self, token):
        if not token:
            raise NotLoggedInError("nobody")
        return await real(self, token)

    monkeypatch.setattr(Names, "who", known)

    async def story(ada, _):
        project = await ada.project()
        other = ada.name
        if who != "ada":
            other = f"new-{uuid4()}" if who else ""
        headers_ = {"X-File-Name": "x.pdf", "Authorization": f"Bearer {other}"} | headers
        reply = await ada("POST", f"/projects/{project}/documents", content=file, headers=headers_)
        return reply, await ada.documents(project)

    reply, documents = run(story)
    assert (reply.status_code, reply.json()) == (status, {"detail": word})
    assert documents == stored(folder) == []


def test_a_file_that_says_itself_that_its_too_large_isnt_even_received(run):
    taken = []

    async def parts():
        taken.append("a part of it")
        yield b"%PDF-1.7"

    async def story(ada, _):
        address = f"/projects/{await ada.project()}/documents"
        headers = {"X-File-Name": "x.pdf", "Content-Length": "20000001"}
        return await ada("POST", address, content=parts(), headers=headers)

    assert run(story).status_code == 413
    assert taken == []


def test_a_very_long_name_is_cut(run):
    async def story(ada, _):
        return (await ada.upload(await ada.project(), name="x" * 300 + ".pdf")).json()["name"]

    assert run(story) == "x" * 200


def test_the_limits_of_an_account(run, monkeypatch, folder):
    monkeypatch.setattr(store, "MOST_DOCUMENTS", 2)
    monkeypatch.setattr(store, "MOST_BYTES", 1000)

    async def story(ada, bob):
        one, two = await ada.project(), await ada.project()
        said = [
            await ada.upload(one, b"a" * 300),
            await ada.upload(one, b"a" * 300, "the same.txt"),
            await ada.upload(two, b"a" * 300),  # in another project, that's another matter
            await ada.upload(one, b"b" * 401),
            await ada.upload(one, b"b" * 400),
            await ada.upload(one, b"c"),
            await bob.upload(await bob.project(), b"a" * 300),
            await bob.upload(one, b"d" * 300),
        ]
        return [(reply.status_code, reply.json().get("detail")) for reply in said]

    assert run(story) == [
        (201, None),
        (409, "already_there"),
        (201, None),
        (409, "no_room"),
        (201, None),
        (409, "too_many_documents"),
        (201, None),
        (404, "not_there"),
    ]
    assert len(stored(folder)) == 4


def test_ten_uploads_at_the_same_moment_keep_to_the_limit(run, monkeypatch):
    monkeypatch.setattr(store, "MOST_DOCUMENTS", 3)

    async def story(ada, _):
        one, two = await ada.project(), await ada.project()
        ten = await asyncio.gather(*[ada.upload(one, f"No. {n}".encode()) for n in range(10)])
        same = await asyncio.gather(*[ada.upload(two, b"the same") for _ in range(4)])
        return sorted(r.status_code for r in ten), sorted(r.status_code for r in same)

    assert run(story, queue=Later()) == ([201] * 3 + [409] * 7, [201] + [409] * 3)


def test_two_uploads_into_two_projects_count_each_other(run, monkeypatch):
    """All files of an account have one limit together. Here, the second one comes when the first
    has counted and hasn't stored anything yet."""
    monkeypatch.setattr(store, "MOST_BYTES", 500)
    real = store._all

    async def slowly(db, kind, query, values=()):
        if query.startswith("insert into document"):
            await asyncio.sleep(0.3)
        return await real(db, kind, query, values)

    monkeypatch.setattr(store, "_all", slowly)

    async def story(ada, _):
        one, two = await ada.project(), await ada.project()
        both = await asyncio.gather(ada.upload(one, b"a" * 300), ada.upload(two, b"b" * 300))
        return sorted(reply.status_code for reply in both)

    assert run(story, queue=Later()) == [201, 409]


def test_a_file_that_failed_can_be_added_again(run, folder, monkeypatch):
    async def broken(*_):
        raise reading.ReaderBrokenError("KeyError in _joined, line 7")

    async def story(ada, _):
        project = await ada.project()
        with monkeypatch.context() as patch:
            patch.setattr(work.reading, "read", broken)
            await ada.upload(project)
        [first] = await ada.documents(project)
        again = await ada.upload(project)
        [second] = await ada.documents(project)
        return first, again.status_code, second

    first, again, second = run(story)
    assert (first["state"], first["problem"]) == ("failed", "our_mistake")
    assert (again, second["state"]) == (201, "ready")
    assert first["id"] != second["id"]
    assert len(stored(folder)) == 1


# ---------------------------------------------------------------- when something is down
class Shelf(laptop.Folder):
    """A folder in which one thing goes wrong."""

    def __init__(self, path, fails=(), before_put=None):
        super().__init__(path)
        self.fails, self.before_put = set(fails), before_put

    async def _maybe(self, what):
        if what in self.fails:
            raise GoogleDownError("HTTP 503")

    async def put(self, name, file):
        await self._maybe("put")
        if self.before_put:
            await self.before_put(name)
        await super().put(name, file)

    async def get(self, name):
        await self._maybe("get")
        return await super().get(name)

    async def delete(self, name):
        await self._maybe("delete")
        await super().delete(name)


def test_an_upload_that_we_cant_store_leaves_nothing_behind(run, folder):
    shelf = Shelf(folder, ["put"])

    async def story(ada, _):
        project = await ada.project()
        refused = await ada.upload(project)
        nothing = await ada.documents(project)
        shelf.fails.clear()
        return refused, nothing, await ada.upload(project)

    refused, nothing, again = run(story, files=shelf)
    assert (refused.status_code, refused.json()) == (503, {"detail": "projects_down"})
    assert (nothing, again.status_code) == ([], 201)


def test_an_upload_that_somebody_stops(run, folder, capsys):
    async def story(ada, _):
        project = await ada.project()

        async def half():
            yield LEASE[:1000]
            raise ClientDisconnect  # what the server gets to hear when a browser hangs up

        await ada.upload(project, half())
        return await ada.documents(project)

    assert run(story) == stored(folder) == []
    assert "ERROR" not in capsys.readouterr().out  # nothing is wrong with us


def test_whoever_deletes_during_the_upload_gets_what_they_want(run, folder):
    """In another tab. The row is there already, and the file is still on its way."""
    shelf = Shelf(folder)

    async def story(ada, _):
        project = await ada.project()

        async def delete(name):
            await ada("DELETE", f"/documents/{name.partition('/')[2]}")

        shelf.before_put = delete
        return await ada.upload(project), await ada.documents(project)

    reply, documents = run(story, files=shelf)
    assert (reply.status_code, documents, stored(folder)) == (404, [], [])


def test_the_project_that_changed_last_stands_first(run):
    async def story(ada, _):
        one, two = await ada.project("one"), await ada.project("two")

        async def names():
            return [project["name"] for project in (await ada("GET", "/projects")).json()]

        said = [await names()]
        made = await ada.upload(one)
        said.append(await names())
        await ada.upload(two)
        said.append(await names())
        await ada("DELETE", f"/documents/{made.json()['id']}")
        return [*said, await names()]

    assert run(story) == [["two", "one"], ["one", "two"], ["two", "one"], ["one", "two"]]


def test_a_file_that_cant_go_now_goes_the_next_time(run, folder, rows):
    shelf = Shelf(folder, ["delete"])

    async def story(ada, _):
        one, two = await ada.project(), await ada.project()
        await ada.upload(one)
        await ada.upload(two)
        first = await ada("DELETE", f"/projects/{one}")  # with all that is in it
        waiting = len(stored(folder)), rows("select count(*) from trash")
        shelf.fails.clear()
        second = await ada("DELETE", f"/projects/{two}")
        return first.status_code, waiting, second.status_code

    assert run(story, files=shelf) == (204, (2, [(1,)]), 204)
    assert stored(folder) == []
    assert rows("select count(*) from trash") == [(0,)]


@pytest.mark.parametrize("state", ["waiting", "reading"])
def test_a_document_that_the_queue_has_lost_comes_back(run, rows, state):
    """Or one whose reader has died, and the queue has given up."""
    lost, line = Later(GoogleDownError("HTTP 503")), []

    async def story(ada, _):
        project = await ada.project()
        made = await ada.upload(project)
        lost.error = None
        [soon] = await ada.documents(project)
        line.extend(lost.line)  # too early: the queue may only be slow
        rows("update document set state = %s where id = %s", state, soon["id"])
        rows(LONG_AGO, soon["id"])
        await ada.documents(project)
        await ada.documents(project)
        return made, soon

    made, soon = run(story, queue=lost)
    assert (made.status_code, soon["state"], line) == (201, "waiting", [])
    assert lost.line == [UUID(made.json()["id"])]  # once, however often somebody looks


# ---------------------------------------------------------------- the one who reads
@pytest.fixture
def reader(run, rows, folder, database):
    """Somebody has added a document. Then `await story(reader, store, document)`."""

    def go(story, file=LEASE, shelf=None, models=None):
        line = Later()

        async def upload(ada, _):
            await ada.upload(await ada.project(), file)

        run(upload, queue=line)
        [document] = line.line

        async def told():
            async with Store(laptop.APP.format(database), wait=2) as theirs:
                files = shelf or laptop.Folder(folder)
                await story(Reader(theirs, files, models or OwnFakes(), MODEL), theirs, document)
            what = "select state, problem, pages, tries from document where id = %s"
            return (*rows(what, document), len(passages(rows, document)))

        return asyncio.run(told())

    return go


def test_a_second_call_finds_nothing_to_do(reader, monkeypatch):
    async def story(theirs, _, document):
        await theirs.read(document)
        monkeypatch.setattr(work.reading, "read", None)
        await theirs.read(document)
        await theirs.read(uuid4())  # nobody's

    assert reader(story) == (("ready", None, 2, 1), 1)


def test_two_calls_at_the_same_moment(reader, monkeypatch):
    real, begun, go_on = reading.read, asyncio.Event(), asyncio.Event()

    async def slow(*given):
        begun.set()
        await go_on.wait()
        return await real(*given)

    monkeypatch.setattr(work.reading, "read", slow)

    async def story(theirs, _, document):
        first = asyncio.create_task(theirs.read(document))
        await begun.wait()
        with pytest.raises(BusyError):
            await asyncio.wait_for(theirs.read(document), 5)
        go_on.set()
        await first

    assert reader(story) == (("ready", None, 2, 1), 1)


def test_whoever_comes_too_late_cant_write_any_more(reader, rows):
    """The first one hangs for minutes, the second does the work, and then the first wakes up."""

    async def story(_, rows_of, document):
        first = await rows_of.begin_reading(document)
        rows(LONG_AGO, document)
        second = await rows_of.begin_reading(document)
        old, new = ([{"page": 1, "heading": "", "text": said, "marks": []}] for said in "ab")
        assert await rows_of.finish_reading(first, 9, 0, old) == "gone"
        assert await rows_of.fail_reading(first, "damaged") == "gone"
        await rows_of.put_back(first)
        assert await rows_of.finish_reading(second, 1, 0, new) == "ready"
        assert await rows_of.finish_reading(second, 1, 0, new) == "gone"
        assert passages(rows, document) == ["b"]

    assert reader(story) == (("ready", None, 1, 2), 1)


def test_a_file_that_ends_the_whole_program_three_times_isnt_tried_again(reader, rows):
    async def story(theirs, rows_of, document):
        for _ in range(3):
            assert await rows_of.begin_reading(document)  # and then nobody hears of it again
            rows(
                "update document set changed = now() - interval '6 minutes' where id = %s", document
            )
        await theirs.read(document)

    assert reader(story) == (("failed", "too_hard", 0, 3), 0)


def test_if_the_files_are_down_the_document_waits(reader, folder):
    shelf = Shelf(folder, ["get"])

    async def story(theirs, _, document):
        for _ in range(5):  # that's no fault of the file, so nobody counts it
            with pytest.raises(GoogleDownError):
                await theirs.read(document)

    assert reader(story, shelf=shelf) == (("waiting", None, 0, 0), 0)


def test_a_document_without_its_file(reader, folder):
    async def story(theirs, _, document):
        for file in stored(folder):
            file.unlink()
        await theirs.read(document)

    assert reader(story) == (("failed", "lost", 0, 1), 0)


def test_a_document_that_goes_while_somebody_reads_it(reader, rows, monkeypatch, folder):
    real = reading.read

    async def read(*given):
        rows("delete from document where state = 'reading'")
        return await real(*given)

    monkeypatch.setattr(work.reading, "read", read)

    async def story(theirs, _, document):
        await theirs.read(document)

    assert reader(story) == (0,)  # no row, and no passages
    assert stored(folder) == []


def test_all_documents_of_an_account_together_have_a_limit(run, monkeypatch):
    monkeypatch.setattr(store, "MOST_PAGES", 3)

    async def story(ada, _):
        project = await ada.project()
        for n in range(3):
            await ada.upload(project, a_pdf(page(f"No. {n}"), page(RENT)), f"{n}.pdf")
        return [(d["name"], d["state"], d["problem"]) for d in await ada.documents(project)]

    assert run(story) == [
        ("0.pdf", "ready", None),
        ("1.pdf", "failed", "too_many_pages"),
        ("2.pdf", "failed", "too_many_pages"),
    ]


def test_two_documents_that_only_fit_one_by_one(reader, rows, monkeypatch):
    """Both have been read at the same time, when there was still room for each."""
    monkeypatch.setattr(store, "MOST_PAGES", 3)

    async def story(theirs, _, document):
        real = reading.read

        async def read(*given):
            rows(
                """insert into document
                     (owner, project, name, kind, bytes, fingerprint, state, pages)
                   select owner, project, 'other', 'pdf', 1, sha256('other'), 'ready', 2
                   from document where id = %s""",
                document,
            )
            return await real(*given)

        monkeypatch.setattr(work.reading, "read", read)
        await theirs.read(document)

    assert reader(story) == (("failed", "too_many_pages", 0, 1), 0)


def test_two_documents_that_end_at_the_same_moment(run, monkeypatch):
    """Each of them alone would still fit."""
    monkeypatch.setattr(store, "MOST_PAGES", 3)
    real = store._end

    async def slowly(*given):
        await asyncio.sleep(0.3)
        return await real(*given)

    monkeypatch.setattr(store, "_end", slowly)

    async def story(ada, _):
        project = await ada.project()
        files = [a_pdf(page(f"No. {n}"), page(RENT)) for n in range(2)]
        await asyncio.gather(*[ada.upload(project, file) for file in files])
        return sorted(document["state"] for document in await ada.documents(project))

    assert run(story) == ["failed", "ready"]


# ---------------------------------------------------------------- the meaning of its passages
BOOK = "\n\n".join(f"Chapter {n}\n\n{f'Number {n} is here. ' * 80}" for n in range(7)).encode()


def models_of(rows, document):
    query = "select model from passage where document = %s order by place"
    return [model for (model,) in rows(query, document)]


def test_each_passage_gets_numbers_for_its_meaning(reader, rows, monkeypatch):
    monkeypatch.setattr(work, "AT_ONCE", 3)
    models = OwnFakes()

    async def story(theirs, _, document):
        await theirs.read(document)
        assert models_of(rows, document) == [MODEL] * 7
        # Its own numbers, and not those of the passage next to it.
        [(first, last)] = rows(
            """select (select embedding::text from passage where document = %s and place = 0),
                      (select embedding::text from passage where document = %s and place = 6)""",
            *(document, document),
        )
        sent = [text for _, body in models.asked for text in body["input"]]
        [one, two] = (await StandIns().embed({"input": [sent[0], sent[6]]}))["data"]
        assert json.loads(first) == pytest.approx(one["embedding"], abs=1e-3)
        assert json.loads(last) == pytest.approx(two["embedding"], abs=1e-3)
        assert first != last
        # With the name of its document and its heading, which the text alone doesn't say.
        assert sent[2].startswith("lease.pdf\nChapter 2\nChapter 2\n\nNumber 2 is here.")

    reader(story, BOOK, models=models)
    assert [len(body["input"]) for _, body in models.asked] == [3, 3, 1]


def test_if_the_model_is_down_we_go_on_where_we_were(reader, rows, monkeypatch, capsys):
    """The file isn't read a second time, and no passage is paid twice."""
    monkeypatch.setattr(work, "AT_ONCE", 2)
    monkeypatch.setattr(work, "CALLS", 2)
    real, read = reading.read, []

    async def counted(*given):
        read.append(1)
        return await real(*given)

    monkeypatch.setattr(work.reading, "read", counted)
    models, down = OwnFakes(), ServiceError("embed: HTTP 503")
    good = StandIns().embed
    asked = []

    async def embed(body):
        asked.append(len(body["input"]))
        if len(asked) == 3:  # the first one of the second round
            raise down
        return await good(body)

    models.embed = embed

    async def story(theirs, _, document):
        with pytest.raises(ServiceError):
            await theirs.read(document)
        # The other call of that round was on its way already. What it has brought is kept.
        assert models_of(rows, document) == [MODEL] * 4 + [None] * 2 + [MODEL]
        await theirs.read(document)
        assert models_of(rows, document) == [MODEL] * 7
        await theirs.read(document)

    reader(story, BOOK, models=models)
    assert (asked, read) == ([2, 2, 2, 1, 2], [1])


def test_a_document_is_ready_when_its_meaning_is_known(run, rows):
    """Or somebody would hear "your documents don't say" because half of the search is missing."""
    models = OwnFakes(embed=[ServiceError("embed: HTTP 503")])

    async def story(ada, _):
        project = await ada.project()
        await ada.upload(project)
        [before] = await ada.documents(project)
        stored = rows("select state from document where id = %s", before["id"])
        del models._answers["embed"]
        await ada.client._transport.app.state.queue.add(UUID(before["id"]))  # it comes back
        [after] = await ada.documents(project)
        return before["state"], stored, after["state"]

    assert run(story, models=models) == ("reading", [("ready",)], "ready")


def test_after_a_change_of_the_model_every_passage_gets_new_numbers(run, rows, monkeypatch):
    """Whoever opens the project sets it going, once. The file isn't read again."""
    line = Later()

    async def story(ada, _):
        project = await ada.project()
        made = (await ada.upload(project)).json()["id"]
        rows("update document set state = 'ready' where id = %s", made)
        rows(
            """insert into passage (owner, document, place, heading, text, marks, embedding, model)
               select owner, id, 0, '', 'old', '[]', '[1, 2]', 'old/model' from document
               where id = %s""",
            made,
        )
        line.line.clear()
        [soon] = await ada.documents(project)
        early = list(line.line)
        rows(LONG_AGO, made)
        await ada.documents(project)
        await ada.documents(project)
        return soon, early, made

    soon, early, made = run(story, queue=line)
    assert (soon["state"], early) == ("reading", [])  # the queue may only be slow
    assert line.line == [UUID(made)]


# ---------------------------------------------------------------- the log, and the queue's address
def test_the_log_says_what_it_took_and_nothing_of_what_it_was(run, monkeypatch):
    lines = []

    class Lines(logging.Handler):
        def emit(self, record):
            lines.append(record)

    ours, there = logging.getLogger("evidence_engine"), Lines()
    ours.addHandler(there)
    real, times = reading.read, []

    async def sometimes_broken(*given):
        times.append(1)
        if len(times) == 2:
            raise reading.ReaderBrokenError("KeyError in _joined, line 7")
        return await real(*given)

    monkeypatch.setattr(work.reading, "read", sometimes_broken)

    async def story(ada, _):
        project = await ada.project("A secret project")
        made = await ada.upload(project, name="a secret name.pdf")
        await ada.upload(project, b"a secret text", name="another secret name.txt")
        return ada.name, made.json()["id"]

    ada, document = run(story)
    ours.removeHandler(there)
    said = json.dumps([vars(line) for line in lines], default=str)
    assert "secret" not in said
    assert ada not in said
    [first, meaning, bug, second] = [line for line in lines if line.name.endswith("work")]
    for line in (first, meaning):
        took = line.file.pop("seconds")
        assert line.file.pop("document") == document  # and not whose it is
        assert 0 <= took < 5
    assert first.file == {
        **{"kind": "pdf", "bytes": len(LEASE), "pages": 2, "pictures": 0, "passages": 1},
        **{"state": "ready", "problem": None, "try": 1},
    }
    assert meaning.file == {
        **{"passages": 1, "embedded": 1, "model": MODEL, "tokens": 0, "cost": 0.0}
    }
    assert (bug.levelname, bug.where) == ("ERROR", "KeyError in _joined, line 7")
    assert (second.file["state"], second.file["problem"]) == ("failed", "our_mistake")


class OurQueue:
    async def check(self, token):
        if token != "signed by Google":
            raise NotLoggedInError("another account at Google")


def test_the_address_for_the_queue(database, folder, run, rows, capsys):
    line = Later()

    async def upload(ada, _):
        await ada.upload(await ada.project())
        return (await ada("POST", f"/work/{line.line[0]}")).status_code

    assert run(upload, queue=line) == 404  # on a laptop, there's no such address
    [document] = line.line

    async def calls():
        there, models = Store(laptop.APP.format(database), wait=2), OwnFakes()
        shelf = laptop.Folder(folder)
        app = create_app(models, login=Names(), store=there, files=shelf, traces=False)
        web = httpx2.ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=web, base_url="http://test") as client,
        ):
            app.state.queue_login = OurQueue()
            queue, ada = Visitor(client, "signed by Google"), Visitor(client, "ada")
            address = f"/work/{document}"
            stranger = await ada("POST", address)
            nobody = await client.post(f"/v1{address}")
            before = rows("select state from document where id = %s", document)
            await there.begin_reading(document)
            busy = await queue("POST", address)
            rows("update document set state = 'waiting' where id = %s", document)
            models._answers["embed"] = [ServiceError("embed: HTTP 502")]
            down = await queue("POST", address)
            models._answers["embed"] = [RefusedError("embed: HTTP 401")]
            refused = await queue("POST", address)
            del models._answers["embed"]
            done, twice = await queue("POST", address), await queue("POST", address)
            replies = (stranger, nobody, busy, down, refused, done, twice)
            return [reply.status_code for reply in replies], before

    replies, before = asyncio.run(calls())
    assert replies == [401, 401, 503, 503, 503, 204, 204]
    assert before == [("waiting",)]
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    said = [(line["severity"], line["why"]) for line in lines if "can't be reached" in str(line)]
    # A person has to look at the second one: a key is wrong, and waiting won't help.
    assert said == [("WARNING", "embed: HTTP 502"), ("ERROR", "embed: HTTP 401")]
    assert rows("select state from document where id = %s", document) == [("ready",)]


def test_the_queue_of_the_laptop_goes_on_after_a_failure():
    class Sometimes:
        def __init__(self):
            self.seen, self.done = [], asyncio.Event()

        async def read(self, document):
            self.seen.append(document)
            if len(self.seen) == 1:
                raise GoogleDownError("HTTP 503")
            if len(self.seen) == 3:
                self.done.set()

    async def go():
        theirs: Any = Sometimes()
        queue: Any = laptop.HereAndNow(theirs, pause=0.01)
        await queue.add("a")
        await queue.add("a")  # it's in the line already
        await queue.add("b")
        await theirs.done.wait()
        return theirs.seen

    assert asyncio.run(asyncio.wait_for(go(), 5)) == ["a", "b", "a"]


def test_only_a_few_files_lie_in_our_memory_at_once(run, monkeypatch):
    now, most = [0], [0]
    real = api._received

    async def counted(request):
        now[0] += 1
        most[0] = max(most)
        most.append(now[0])
        await asyncio.sleep(0.02)
        file = await real(request)
        now[0] -= 1
        return file

    monkeypatch.setattr(api, "_received", counted)

    async def story(ada, _):
        project = await ada.project()
        files = [ada.upload(project, f"No. {n}".encode()) for n in range(12)]
        return [reply.status_code for reply in await asyncio.gather(*files)]

    assert run(story, queue=Later()) == [201] * 12
    assert max(most) == 4
