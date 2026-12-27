"""The live services: OpenAlex and OpenRouter over HTTP.

This file only sends and sorts failures into the three kinds. It never repeats a call: that
happens in one place, the pipeline, where the deadline is known.
"""

from datetime import UTC, datetime, timedelta

import httpx2
from pydantic import SecretStr

from evidence_engine.services.interface import Json, RefusedError, ServiceError, UsedUpError
from evidence_engine.settings import Settings

OPENALEX = "https://api.openalex.org/works"


class LiveServices:
    def __init__(self, client: httpx2.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._closed: dict[str, datetime] = {}  # don't ask before this time

    async def search(self, params: dict[str, str]) -> Json:
        headers = _bearer(self._settings.openalex_api_key)
        request = self._client.build_request("GET", OPENALEX, params=params, headers=headers)
        return await self._send("search", request)

    async def model(self, step: str, body: Json) -> Json:
        headers = _bearer(self._settings.openrouter_api_key)
        url = f"{self._settings.openrouter_url}/chat/completions"
        request = self._client.build_request("POST", url, json=body, headers=headers)
        answer = await self._send("model", request)
        # A failure while the model writes comes with status 200 and stands in the body.
        choices = answer.get("choices") or [{}]
        if answer.get("error") or choices[0].get("error") or not choices[0]:
            raise ServiceError(f"model: no answer for the step {step!r}")
        return answer

    async def _send(self, service: str, request: httpx2.Request) -> Json:
        until = self._closed.get(service)
        if until is not None and datetime.now(UTC) < until:
            raise UsedUpError(service, until)
        try:
            response = await self._client.send(request)
            if response.status_code == 200:
                return response.json()
        except (httpx2.HTTPError, ValueError) as error:  # ValueError: the body isn't JSON
            raise ServiceError(f"{service}: {type(error).__name__}") from error

        until = _refill(service, response)
        if until is not None:
            self._closed[service] = until
            raise UsedUpError(service, until)
        # Only the number goes into the message: a body could repeat what we sent.
        message = f"{service}: HTTP {response.status_code}"
        if response.status_code in (408, 429) or response.status_code >= 500:
            raise ServiceError(message)
        raise RefusedError(message)


def _bearer(key: SecretStr | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {key.get_secret_value()}"} if key else {}


def _refill(service: str, response: httpx2.Response) -> datetime | None:
    """When does the budget refill? None: this failure has nothing to do with a budget."""
    now = datetime.now(UTC)
    if service == "search":
        used_up = response.status_code == 429 and "daily_budget" in response.text
    else:  # a limit on the key can come as 402 or as 403
        used_up = response.status_code == 402 or (
            response.status_code == 403 and "key_limit" in response.text
        )
    if not used_up:
        return None
    seconds = response.headers.get("Retry-After") or response.headers.get("X-RateLimit-Reset", "")
    if service == "search" and seconds.isdigit():
        return now + timedelta(seconds=int(seconds))
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return midnight if service == "model" else now + timedelta(hours=1)
