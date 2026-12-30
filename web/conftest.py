"""What the tests in a browser get: two people, and a site with everything behind it. That needs the
database and Google's stand-in for its login: `docker compose up -d --wait`.

Nothing leaves this machine: the browser may not ask for anything else either.
"""

from uuid import uuid4

import httpx2
import pytest

from evals import laptop
from evals.lab import create_lab
from evidence_engine.documents.store import Store
from tests.browser import SITE, Visit, browser_at, running
from tests.conftest import database, nobody_outside  # noqa: F401 - fixtures

OWNER = {"Authorization": "Bearer owner"}  # the stand-in's word for somebody who may do everything


@pytest.fixture
def people():
    """Addresses of two people. Afterwards their logins go away, and nobody else's: the stand-in
    also belongs to the lab."""
    ada, bob = (f"{name}-{uuid4().hex[:8]}@test.example" for name in ("ada", "bob"))
    yield ada, bob
    accounts = (
        f"{laptop.LOGIN}/identitytoolkit.googleapis.com/v1/projects/{laptop.PROJECT}/accounts"
    )
    found = httpx2.post(f"{accounts}:lookup", json={"email": [ada, bob]}, headers=OWNER).json()
    for one in found.get("users", []):
        httpx2.post(f"{accounts}:delete", json={"localId": one["localId"]}, headers=OWNER)


@pytest.fixture
def site(database, people, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.chdir(tmp_path)  # no .env here, so no key is loaded
    try:
        laptop.like_a_new_project()
    except httpx2.ConnectError:
        pytest.fail("needs the login: docker compose up -d --wait")
    store = Store(laptop.APP.format(database), wait=2)
    own = {"store": store, "files": laptop.Folder(tmp_path / "files")}
    with running(create_lab(pace=0, login=laptop.LaptopLogin(), **own)):
        yield SITE


@pytest.fixture
def phone(site):
    with browser_at("about:blank", 360) as page:
        yield Visit(page)
