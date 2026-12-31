"""The service's settings, read from environment variables (and from a .env file in development).

Every setting is declared here once, typed and validated, so a missing or wrong value fails at
startup with a clear message instead of deep inside a request. Code reads settings only through
get_settings(); nothing else in the package reads os.environ.
"""

from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Each field is one environment variable, named in capitals: log_level is LOG_LEVEL."""

    model_config = SettingsConfigDict(
        env_file=".env",  # development only; in production the variables come from Secret Manager
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # "KEY=" in .env means: not set
        extra="ignore",  # .env may also hold values for other tools
        frozen=True,  # settings never change after startup
        hide_input_in_errors=True,  # a key pasted into the wrong line must not land in the logs
    )

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    # The two outside services. A SecretStr prints as **********, so a key can't slip into a log.
    openalex_api_key: SecretStr | None = None  # without it: a small free budget
    openrouter_api_key: SecretStr | None = None  # without it: no model, so no answers
    openrouter_url: str = "https://openrouter.ai/api/v1"
    model: str = "anthropic/claude-haiku-5.5"  # fills in the forms
    embedding_model: str = "openai/text-embedding-3-small"  # the meaning of a passage, in numbers
    rerank_model: str = "cohere/rerank-5-fast"  # which passages fit a question best
    review_model: str = "openai/gpt-6-luna"  # judges answers in the evals, never in a request

    # A trace of each question, without the visitor's words. Without this key there is none.
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "evidence-engine-dev"  # a release has one of its own
    langsmith_endpoint: str = "https://api.smith.langchain.com"  # Europe has another one

    # Your own documents: a Postgres, the project at Google's Firebase that knows who somebody is, a
    # bucket for the files, and a queue that calls us to read them. All of these or none: without
    # them, the app answers from papers only.
    database_url: SecretStr | None = None
    firebase_project: str | None = None
    files_bucket: str | None = None
    work_queue: str | None = None  # projects/.../locations/.../queues/...
    work_account: str | None = None  # the account at Google that signs the calls of the queue
    api_address: str | None = None  # where the queue finds us
    database_owner_url: SecretStr | None = None  # for documents/migrate.py, never for the app

    page_origin: str = "http://localhost:3000"  # the only page that may call the API
    release: str = "dev"  # the commit: code, prompts and model name together

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_case_level(cls, value: object) -> object:
        """Accept LOG_LEVEL=debug as well as DEBUG."""
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _own_documents_need_all(self) -> Self:
        needed = ("database_url", "firebase_project", "files_bucket")
        needed += ("work_queue", "work_account", "api_address")
        missing = [name.upper() for name in needed if getattr(self, name) is None]
        if 0 < len(missing) < len(needed):
            raise ValueError(f"your own documents need these as well: {', '.join(missing)}")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the settings, read once per process. Tests call get_settings.cache_clear()."""
    return Settings()
