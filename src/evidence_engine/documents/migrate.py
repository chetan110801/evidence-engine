"""Brings the tables of a database up to date: the files in tables/, one after the other, each once.

    uv run python -m evidence_engine.documents.migrate

It needs two addresses. DATABASE_OWNER_URL belongs to the owner of the tables. DATABASE_URL is the
one that the app uses, with the role "app", which this command makes. The app never gets the first.

A file that has run is never changed again: the next change is a new file. While a release is under
way, the version before it still works with the new tables. So a file only adds. What nobody needs
any more goes with the release after that.
"""

import hashlib
import sys
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from evidence_engine.settings import get_settings

FILES = Path(__file__).parent / "tables"
LOCK = 20261230  # any number, as long as it's always the same


class ChangedFileError(Exception):
    """A file isn't what it was when it ran. Then nobody knows what the tables look like."""


def make_role(owner: str, app: str) -> None:
    """The role of the app, with the password from its address. It may log in, and nothing else."""
    given = conninfo_to_dict(app)
    if given.get("user") != "app" or not given.get("password"):
        raise ValueError('DATABASE_URL has to name the role "app" and its password')
    with psycopg.connect(owner) as db:
        db.execute("select pg_advisory_xact_lock(%s)", [LOCK])
        there = db.execute("select 1 from pg_roles where rolname = 'app'").fetchone()
        verb = sql.SQL("alter" if there else "create")
        password = sql.Literal(given["password"])
        db.execute(sql.SQL("{} role app login password {}").format(verb, password))


def migrate(owner: str, files: Path = FILES) -> list[str]:
    """Run what hasn't run yet. All in one transaction: after a mistake, everything is as before."""
    with psycopg.connect(owner) as db:
        db.execute("select pg_advisory_xact_lock(%s)", [LOCK])  # a second one waits, and is done
        db.execute(
            """create table if not exists migration (
                 name text primary key,
                 fingerprint text not null,
                 since timestamptz not null default now())"""
        )
        done = dict(db.execute("select name, fingerprint from migration").fetchall())
        ran = []
        for file in sorted(files.glob("*.sql")):
            text = file.read_bytes()
            fingerprint = hashlib.sha256(text).hexdigest()
            if file.name not in done:
                db.execute(text)
                db.execute(
                    "insert into migration (name, fingerprint) values (%s, %s)",
                    [file.name, fingerprint],
                )
                ran.append(file.name)
            elif done[file.name] != fingerprint:
                raise ChangedFileError(f"{file.name} has changed since it ran. Write a new file.")
    return ran


if __name__ == "__main__":
    settings = get_settings()
    if settings.database_owner_url is None or settings.database_url is None:
        sys.exit("Set DATABASE_OWNER_URL and DATABASE_URL.")
    make_role(
        settings.database_owner_url.get_secret_value(), settings.database_url.get_secret_value()
    )
    print("Ran:", migrate(settings.database_owner_url.get_secret_value()) or "nothing, all is done")
