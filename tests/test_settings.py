"""Settings: defaults, environment variables, validation, and errors that don't print values."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from evidence_engine.settings import Settings, get_settings

_VARIABLES = ("LOG_LEVEL", "LOG_FORMAT", "DATABASE_URL", "FIREBASE_PROJECT")


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start each test with none of the settings' variables set."""
    for name in _VARIABLES:
        monkeypatch.delenv(name, raising=False)


def _from_environment_only() -> Settings:
    """Settings from environment variables alone, ignoring any developer's .env file."""
    return Settings(_env_file=None)


def test_defaults() -> None:
    settings = _from_environment_only()
    assert settings.log_level == "INFO"
    assert settings.log_format == "json"


@pytest.mark.parametrize(
    ("name", "value"),
    [("DATABASE_URL", "postgresql://app:secret@host/x"), ("FIREBASE_PROJECT", "ours")],
)
def test_a_database_without_a_login_never_starts(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    """Nor the other way round. Only with both does anybody know whose documents these are."""
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match="belong together") as error:
        _from_environment_only()
    assert "secret" not in str(error.value)


def test_values_come_from_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "console")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    settings = _from_environment_only()
    assert settings.log_format == "console"
    assert settings.log_level == "DEBUG"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LOG_LEVEL", "LOUD"),
        ("LOG_FORMAT", "xml"),
    ],
)
def test_invalid_values_fail_at_startup(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        _from_environment_only()


def test_an_error_names_the_setting_but_not_the_value(monkeypatch: pytest.MonkeyPatch) -> None:
    """A key pasted into the wrong line of .env must not end up in the logs."""
    monkeypatch.setenv("LOG_LEVEL", "a-secret-in-the-wrong-line")
    with pytest.raises(ValidationError) as caught:
        _from_environment_only()
    message = str(caught.value).lower()
    assert "log_level" in message
    assert "a-secret-in-the-wrong-line" not in message


def test_settings_are_read_once_and_cannot_be_changed() -> None:
    first = get_settings()
    assert get_settings() is first
    with pytest.raises(ValidationError):
        # ty rejects this (the model is frozen); the test checks that runtime rejects it too.
        first.log_format = "console"  # ty: ignore[invalid-assignment]


def test_a_test_never_sees_the_developers_own_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its values would change results, and its keys cost money (conftest.py)."""
    (tmp_path / ".env").write_text("LOG_FORMAT=console\nOPENROUTER_API_KEY=a-real-key\n")
    monkeypatch.chdir(tmp_path)
    assert get_settings().log_format == "json"
    assert get_settings().openrouter_api_key is None
