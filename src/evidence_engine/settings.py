"""The service's settings, read from environment variables (and from a .env file in development).

Every setting is declared here once, typed and validated, so a missing or wrong value fails at
startup with a clear message instead of deep inside a request. Code reads settings only through
get_settings(); nothing else in the package reads os.environ.
"""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Each field is one environment variable, named in capitals: log_level is LOG_LEVEL."""

    model_config = SettingsConfigDict(
        env_file=".env",  # development only; in production the variables come from Secret Manager
        env_file_encoding="utf-8",
        extra="ignore",  # .env may also hold values for other tools
        frozen=True,  # settings never change after startup
        hide_input_in_errors=True,  # a key pasted into the wrong line must not land in the logs
    )

    app_env: Literal["dev", "test", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_case_level(cls, value: object) -> object:
        """Accept LOG_LEVEL=debug as well as DEBUG."""
        return value.upper() if isinstance(value, str) else value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the settings, read once per process. Tests call get_settings.cache_clear()."""
    return Settings()
