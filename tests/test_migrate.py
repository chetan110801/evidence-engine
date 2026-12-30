"""The tables come into a database once, all of them or none, and always the same."""

import shutil
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from evals import laptop
from evidence_engine.documents.migrate import FILES, ChangedFileError, make_role, migrate

EVERY = sorted(file.name for file in FILES.glob("*.sql"))


@pytest.fixture
def owner(empty_database):
    return laptop.OWNER.format(empty_database)


@pytest.fixture
def files(tmp_path):
    return shutil.copytree(FILES, tmp_path / "tables")


def tables(owner):
    with psycopg.connect(owner) as db:
        found = db.execute("select tablename from pg_tables where schemaname = 'public'").fetchall()
    return {name for (name,) in found}


def test_each_file_runs_once(owner, files):
    assert migrate(owner, files) == EVERY
    assert migrate(owner, files) == []
    (files / "9999_then.sql").write_text("alter table next add column m int;")
    (files / "9998_next.sql").write_text("create table next (n int);")
    assert migrate(owner, files) == ["9998_next.sql", "9999_then.sql"]
    assert {"account", "project", "next"} <= tables(owner)


def test_two_at_the_same_moment(owner):
    with ThreadPoolExecutor() as pool:
        ran = list(pool.map(lambda _: migrate(owner), range(4)))
    assert sorted(ran) == [[], [], [], EVERY]


def test_a_file_that_has_run_is_never_changed(owner, files):
    migrate(owner, files)
    file = files / EVERY[0]
    file.write_text(file.read_text(encoding="utf-8") + "\n-- a small remark", encoding="utf-8")
    with pytest.raises(ChangedFileError, match=EVERY[0]):
        migrate(owner, files)


def test_after_a_mistake_everything_is_as_before(owner, files):
    (files / "9999_broken.sql").write_text("create table half (n int); create tabel oops;")
    with pytest.raises(psycopg.errors.SyntaxError):
        migrate(owner, files)
    assert tables(owner) == set()


@pytest.mark.parametrize(
    "address",
    ["postgresql://postgres:x@127.0.0.1/x", "postgresql://app@127.0.0.1/x", "postgresql:///x"],
)
def test_the_app_never_gets_the_role_of_the_owner(owner, address):
    with pytest.raises(ValueError, match="the role"):
        make_role(owner, address)
