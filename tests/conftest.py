"""Fixtures shared by all tests, and a rule for them: nobody outside is asked."""

import os
import socket
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from evals import laptop
from evidence_engine.documents.migrate import make_role, migrate
from evidence_engine.settings import Settings, get_settings

HERE = (None, "", "localhost", "127.0.0.1", "::1")


@pytest.fixture(autouse=True, scope="session")
def nobody_outside() -> Iterator[None]:
    """A test that forgets its stand-in would spend money, or send its data to the real
    LangSmith. Here it fails. Not with an OSError: our own code would take that for a bad
    connection and go on. The tests in the browser borrow this rule."""
    look_up = socket.getaddrinfo

    def only_here(host: str | bytes | None, *rest: Any, **more: Any) -> Any:
        if (host.decode() if isinstance(host, bytes) else host) not in HERE:
            pytest.fail(f"a test wants to reach {host!r}")
        return look_up(host, *rest, **more)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket, "getaddrinfo", only_here)
        yield


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each test reads the settings from scratch (get_settings caches them for the process), and
    never from the developer's own .env file."""
    monkeypatch.setattr(Settings, "model_config", {**Settings.model_config, "env_file": None})
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@contextmanager
def _new_database() -> Generator[str]:
    """A new one, and afterwards it goes away again. The one of the lab is never touched."""
    name, server = f"test_{uuid4().hex[:12]}", laptop.OWNER.format("postgres")
    try:
        with psycopg.connect(server, autocommit=True, connect_timeout=3) as db:
            db.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
    except psycopg.OperationalError:
        if "CI" in os.environ:
            raise  # there, a test that is left out would be a hole that nobody notices
        pytest.skip("needs a database: docker compose up -d --wait db")
    make_role(server, laptop.APP.format(name))
    try:
        yield name
    finally:
        with psycopg.connect(server, autocommit=True) as db:
            db.execute(sql.SQL("drop database {} with (force)").format(sql.Identifier(name)))


@pytest.fixture(scope="session")
def database() -> Iterator[str]:
    """The name of a database with all tables. Each process of the tests has one of its own."""
    with _new_database() as name:
        migrate(laptop.OWNER.format(name))
        yield name


@pytest.fixture
def empty_database() -> Iterator[str]:
    with _new_database() as name:
        yield name
