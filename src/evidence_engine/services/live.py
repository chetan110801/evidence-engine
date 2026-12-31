"""The live services: OpenAlex over HTTP, and OpenRouter through LangChain's client. That client
knows no embeddings and no reranker (langchain-openrouter 0.3.1), so those two go out in plain HTTP.

This file only sends and sorts failures into the three kinds. It never repeats a call: that
happens in one place, the pipeline, where the deadline is known.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import httpx
import httpx2

# Not used here. But the library loads its classes only when it needs them, at the first call: a
# fifth of a second on a laptop, in which the first visitor waits, and everybody else, too.
import openrouter.operations.sendchatcompletionrequest  # noqa: F401
from langchain_openrouter import ChatOpenRouter
from openrouter.errors import OpenRouterError
from pydantic import SecretStr

from evidence_engine.services.interface import Json, RefusedError, ServiceError, UsedUpError
from evidence_engine.settings import Settings

OPENALEX = "https://api.openalex.org/works"
# Milliseconds. The pipeline sets the real limits, this one only catches a bug. But without it, the
# library gives up after 5 seconds, and the judge often needs longer.
MOST_TIME = 25_000


class LiveServices:
    def __init__(self, client: httpx2.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._chat = _open_chat(settings)
        self._closed: dict[str, datetime] = {}  # don't ask before this time

    async def search(self, params: dict[str, str]) -> Json:
        self._must_be_open("search")
        key = self._settings.openalex_api_key
        headers = {"Authorization": f"Bearer {key.get_secret_value()}"} if key else {}
        try:
            response = await self._client.get(OPENALEX, params=params, headers=headers)
            if response.status_code == 200:
                return response.json()
        except (httpx2.HTTPError, ValueError) as error:  # ValueError: the body isn't JSON
            raise ServiceError(f"search: {type(error).__name__}") from None
        raise self._failure("search", response.status_code, response.text, response.headers)

    async def model(self, step: str, body: Json) -> Json:
        """LangChain sends the request as our code has built it. The saved answers of the evals
        belong to exactly this one."""
        self._must_be_open("model")
        others = {name: value for name, value in body.items() if name != "messages"}
        try:
            said = await self._chat.ainvoke(body["messages"], **others)
        except OpenRouterError as error:
            raise self._failure("model", error.status_code, error.body, error.headers) from None
        except (httpx.HTTPError, ValueError) as error:
            raise ServiceError(f"model: {type(error).__name__}") from None
        about, usage = said.response_metadata, said.usage_metadata
        # A failure while the model writes comes with status 200, and with half an answer.
        if about.get("finish_reason") == "error":
            raise ServiceError(f"model: no answer for the step {step!r}")
        return {
            "choices": [
                {
                    "finish_reason": about.get("finish_reason"),
                    "message": {"role": "assistant", "content": said.text},
                }
            ],
            "usage": {
                "prompt_tokens": usage["input_tokens"] if usage else 0,
                "completion_tokens": usage["output_tokens"] if usage else 0,
                "cost": about.get("cost"),
            },
        }

    async def embed(self, body: Json) -> Json:
        return await self._plain("embed", "embeddings", body)

    async def rerank(self, body: Json) -> Json:
        return await self._plain("rerank", "rerank", body)

    async def _plain(self, service: str, path: str, body: Json) -> Json:
        self._must_be_open(service)
        key = self._settings.openrouter_api_key
        headers = {"Authorization": f"Bearer {key.get_secret_value()}"} if key else {}
        address = f"{self._settings.openrouter_url}/{path}"
        try:
            response = await self._client.post(address, json=body, headers=headers)
            if response.status_code == 200:
                return response.json()
        except (httpx2.HTTPError, ValueError) as error:
            raise ServiceError(f"{service}: {type(error).__name__}") from None
        raise self._failure(service, response.status_code, response.text, response.headers)

    def _must_be_open(self, service: str) -> None:
        until = self._closed.get(_budget(service))
        if until is not None and datetime.now(UTC) < until:
            raise UsedUpError(service, until)

    def _failure(
        self, service: str, status: int, text: str, headers: Mapping[str, str]
    ) -> ServiceError:
        until = _refill(service, status, text, headers)
        if until is not None:
            self._closed[_budget(service)] = until
            return UsedUpError(service, until)
        # Only the number goes into the message: a body could repeat what we sent.
        message = f"{service}: HTTP {status}"
        # 200: it answered, but with something that nobody can read.
        again = status in (200, 408, 429) or status >= 500
        return ServiceError(message) if again else RefusedError(message)


def _open_chat(settings: Settings) -> ChatOpenRouter:
    key = settings.openrouter_api_key
    return ChatOpenRouter(
        model=settings.model,  # each request names its own
        base_url=settings.openrouter_url,
        api_key=key or SecretStr("none"),  # without a key the app opens, and the model says no
        timeout=MOST_TIME,
        app_url=None,  # otherwise each call says that it comes from LangChain
        app_title=None,
        # No repeats. The obvious `max_retries=0` makes it worse: OpenRouter's library beneath then
        # takes its own rule, and repeats a failed call for up to an hour (langchain-openrouter
        # 0.3.1, openrouter 1.3.352).
        model_kwargs={"retries": None},
    )


def _budget(service: str) -> str:
    """All models are paid with one key. If one of them finds it empty, no other needs to ask."""
    return "search" if service == "search" else "model"


def _refill(service: str, status: int, text: str, headers: Mapping[str, str]) -> datetime | None:
    """When does the budget refill? None: this failure has nothing to do with a budget."""
    now = datetime.now(UTC)
    if service == "search":
        used_up = status == 429 and "daily_budget" in text
    else:  # a limit on the key can come as 402 or as 403
        used_up = status == 402 or (status == 403 and "key_limit" in text)
    if not used_up:
        return None
    seconds = headers.get("Retry-After") or headers.get("X-RateLimit-Reset", "")
    if service == "search" and seconds.isdigit():
        return now + timedelta(seconds=int(seconds))
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return now + timedelta(hours=1) if service == "search" else midnight
