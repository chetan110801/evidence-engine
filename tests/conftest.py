"""Fixtures shared by all tests."""

from collections.abc import Iterator

import pytest

from evidence_engine.settings import get_settings


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    """Each test reads the settings from scratch (get_settings caches them for the process)."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
