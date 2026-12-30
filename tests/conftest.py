"""Fixtures shared by all tests, and a rule for them: nobody outside is asked."""

import socket
from collections.abc import Iterator
from typing import Any

import pytest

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
