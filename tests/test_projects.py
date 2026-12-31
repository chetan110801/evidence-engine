"""The addresses for projects, as a browser calls them: with a token, and with everything that can
go wrong. Who somebody is comes from a stand-in here (test_login.py has the real check)."""

import json
import logging
import re
from pathlib import Path
from uuid import uuid4

import pytest

from evals import laptop
from evidence_engine.api import create_app
from evidence_engine.documents.login import LoginDownError, NotLoggedInError, Person
from evidence_engine.documents.store import Store, StoreBrokenError, StoreDownError
from tests.fakes import one_paper
from tests.test_api import ask, events, talk

PAGE = "http://localhost:3000"


class Names:
    """The token is the name. One that begins with "forged" isn't believed."""

    async def who(self, token):
        if token.startswith("forged") or not token:
            raise NotLoggedInError("forged")
        return Person(token, confirmed=True)


@pytest.fixture
def app(database):
    return create_app(one_paper(), login=Names(), store=Store(laptop.APP.format(database), wait=2))


@pytest.fixture
def ada():
    return f"ada-{uuid4()}"


def call(method, address, token=None, **more):
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    return (method, f"/v1/projects{address}"), {"headers": headers | {"Origin": PAGE}} | more


def named(name):
    return {"json": {"name": name}}


def test_a_project_from_its_first_to_its_last_day(app, ada):
    [none, made, all_of_them] = talk(
        app,
        call("GET", "", ada),
        call("POST", "", ada, **named("The Stoics")),
        call("GET", "", ada),
    )
    assert (none.status_code, none.json()) == (200, [])
    assert made.status_code == 201
    # And nothing about its owner.
    assert set(made.json()) == {"id", "name", "since", "changed", "documents"}
    assert all_of_them.json() == [made.json()]


@pytest.fixture
def two(database, ada):
    """Ada has a project, and Bob knows its address."""
    bob = f"bob-{uuid4()}"

    def new_app():
        store = Store(laptop.APP.format(database), wait=2)
        return create_app(one_paper(), login=Names(), store=store)

    [made] = talk(new_app(), call("POST", "", ada, **named("Secret")))
    return new_app, f"/{made.json()['id']}", bob


def test_somebody_elses_project_looks_like_one_that_doesnt_exist(two, ada):
    new_app, address, bob = two
    for method, more in [("GET", {}), ("PATCH", named("Bob was here")), ("DELETE", {})]:
        theirs, invented = talk(
            new_app(), call(method, address, bob, **more), call(method, f"/{uuid4()}", bob, **more)
        )
        assert theirs.status_code == invented.status_code == 404
        assert theirs.content == invented.content == b'{"detail":"not_there"}'
        assert theirs.headers.items() == invented.headers.items()
    [still] = talk(new_app(), call("GET", address, ada))
    assert still.json()["name"] == "Secret"


def test_a_project_gets_a_new_name_and_goes(two, ada):
    new_app, address, _ = two
    renamed, gone, twice, after = talk(
        new_app(),
        call("PATCH", address, ada, **named("  The \n Stoics ")),
        call("DELETE", address, ada),
        call("DELETE", address, ada),
        call("GET", address, ada),
    )
    assert renamed.json()["name"] == "The Stoics"
    assert (gone.status_code, gone.content) == (204, b"")
    assert (twice.status_code, after.status_code) == (404, 404)


def test_without_a_good_token_nothing_opens(two):
    new_app, address, _ = two
    asked = [
        call(method, where, token, **more)
        for method, where, more in [
            ("GET", "", {}),
            ("POST", "", named("x")),
            ("GET", address, {}),
            ("PATCH", address, named("x")),
            ("DELETE", address, {}),
        ]
        for token in (None, "", "forged")
    ]
    basic = ("GET", "/v1/projects"), {"headers": {"Authorization": "Basic ada"}}
    for reply in talk(new_app(), *asked, basic):
        assert (reply.status_code, reply.json()) == (401, {"detail": "log_in"})
        assert reply.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("sent", "status"),
    [
        ('{"name": "%s"}' % ("x" * 80), 201),
        ('{"name": "  %s  "}' % ("x" * 80), 201),  # blanks at its edges don't count
        ('{"name": "மெய்யியல் 👩‍🔬"}', 201),
        ('{"name": "%s"}' % ("x" * 81), 422),
        ('{"name": "   "}', 422),
        ('{"name": "a\\u0000b"}', 422),  # Postgres can't keep it
        ('{"name": "half \\ud83d"}', 422),
        ('{"name": 5}', 422),
        ("{}", 422),
        ("[", 422),
    ],
)
def test_which_names_a_project_can_have(app, ada, sent, status):
    [reply] = talk(app, call("POST", "", ada, content=sent.encode(), headers=typed(ada)))
    assert reply.status_code == status
    assert "exception" not in reply.text


def typed(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_the_fourth_project_and_an_address_that_isnt_one(app, ada):
    *three, fourth, odd = talk(
        app, *[call("POST", "", ada, **named(f"{n}")) for n in range(4)], call("GET", "/1", ada)
    )
    assert [reply.status_code for reply in three] == [201] * 3
    assert (fourth.status_code, fourth.json()) == (409, {"detail": "too_many_projects"})
    assert odd.status_code == 422


class Broken:
    """A database or a login that fails in one way."""

    def __init__(self, error):
        self.error = error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def projects(self, login):
        raise self.error

    who = projects


@pytest.mark.parametrize(
    ("login", "store", "status", "word"),
    [
        (Names(), Broken(StoreDownError("PoolTimeout")), 503, "projects_down"),
        (Broken(LoginDownError("no keys")), Broken(None), 503, "projects_down"),
        (Names(), Broken(StoreBrokenError("CheckViolation")), 500, "broken"),
        (Names(), Broken(ZeroDivisionError("a bug of ours")), 500, "broken"),
    ],
)
def test_what_the_page_hears_when_something_breaks(login, store, status, word, caplog):
    ours = logging.getLogger("evidence_engine.documents.api")
    ours.addHandler(caplog.handler)  # the app gives the log a new form when it starts
    app = create_app(one_paper(), login=login, store=store)
    reply, papers = talk(app, call("GET", "", "ada-the-first"), ask())
    ours.removeHandler(caplog.handler)
    assert (reply.status_code, reply.json()) == (status, {"detail": word})
    # Without this line the browser hides the reply from the page, and it says "offline".
    assert reply.headers["access-control-allow-origin"] == PAGE
    assert events(papers)[-1][0] == "answer"  # papers need neither of the two
    [line] = caplog.records
    assert line.levelno == (logging.ERROR if status == 500 else logging.WARNING)
    assert "ada-the-first" not in json.dumps(vars(line), default=str)


def test_the_page_may_send_a_token_and_a_stranger_may_not(app):
    asking = {"Access-Control-Request-Method": "DELETE"} | {
        "Access-Control-Request-Headers": "authorization, content-type, x-file-name"
    }
    ours, theirs = talk(
        app,
        (("OPTIONS", "/v1/projects"), {"headers": asking | {"Origin": PAGE}}),
        (("OPTIONS", "/v1/projects"), {"headers": asking | {"Origin": "https://evil.example"}}),
    )
    assert ours.status_code == 200
    assert "DELETE" in ours.headers["access-control-allow-methods"]
    assert "access-control-allow-origin" not in theirs.headers


def test_the_page_has_a_sentence_for_each_of_our_words():
    """Those of the addresses, and those that say why a document can't be read."""
    root = Path(__file__).parents[1]
    ours = root / "src/evidence_engine/documents"
    said = "".join(file.read_text(encoding="utf-8") for file in ours.rglob("*.py"))
    page = (root / "web/lib/texts.ts").read_text(encoding="utf-8")
    replies = r'(?:HTTPStatus\.\w+,|"detail":) "(\w+)"'
    reasons = (
        r'(?:RefusedError|NotReadError|CantReadError|"failed",|problem = |"problem":)\(? ?"(\w+)"'
    )
    words = set(re.findall(replies, said)) | set(re.findall(reasons, said)) | {"lost", "too_hard"}
    assert {"log_in", "not_there", "projects_down", "broken", "no_room", "locked"} < words
    unknown = {"busy", "model_down"}  # only our queue hears those
    assert [word for word in words - unknown if f'case "{word}":' not in page] == []


def test_without_a_database_there_are_papers_and_nothing_else():
    projects, papers = talk(create_app(one_paper()), call("GET", "", "ada"), ask())
    assert projects.status_code == 404
    assert events(papers)[-1][0] == "answer"
