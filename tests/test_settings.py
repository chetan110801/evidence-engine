"""Settings: defaults, environment variables, validation, and errors that don't print values."""

import pytest
from pydantic import ValidationError

from evidence_engine.settings import Settings, get_settings

_VARIABLES = ("APP_ENV", "LOG_LEVEL", "LOG_FORMAT")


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
    assert settings.app_env == "dev"
    assert settings.log_level == "INFO"
    assert settings.log_format == "json"


def test_values_come_from_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    settings = _from_environment_only()
    assert settings.app_env == "prod"
    assert settings.log_level == "DEBUG"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("APP_ENV", "staging"),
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
        first.app_env = "prod"  # ty: ignore[invalid-assignment]
