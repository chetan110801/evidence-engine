"""Fixtures shared by all tests."""

from collections.abc import Iterator

import pytest

from evidence_engine.settings import Settings, get_settings


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each test reads the settings from scratch (get_settings caches them for the process), and
    never from the developer's own .env file."""
    monkeypatch.setattr(Settings, "model_config", {**Settings.model_config, "env_file": None})
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
