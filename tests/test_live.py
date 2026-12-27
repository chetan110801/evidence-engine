"""The live services, with a fake network: which failure is which, and no key in any message."""

import asyncio
import traceback
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from pydantic import SecretStr

from evidence_engine.services.interface import RefusedError, ServiceError, UsedUpError
from evidence_engine.services.live import LiveServices
from evidence_engine.settings import Settings

KEY = "sk-or-v1-secret"


def ask(service, *responses):
    """Send one request for each response. Returns the last result and all requests."""
    requests, left = [], list(responses)

    def network(request):
        requests.append(request)
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def go():
        settings = Settings(openrouter_api_key=SecretStr(KEY), openalex_api_key=SecretStr(KEY))
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(network)) as client:
            live = LiveServices(client, settings)
            for _ in responses:
                try:
                    if service == "search":
                        result = await live.search({"q": "moon"})
                    else:
                        result = await live.model("judge", {"model": "a/model"})
                except ServiceError as error:
                    result = error
            return result

    return asyncio.run(go()), requests


def test_the_key_travels_in_the_header_and_not_in_the_address():
    result, [request] = ask("search", httpx2.Response(200, json={"results": []}))
    assert result == {"results": []}
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    assert KEY not in str(request.url)


@pytest.mark.parametrize("service", ["search", "model"])
@pytest.mark.parametrize(
    ("response", "kind"),
    [
        (httpx2.Response(500), ServiceError),
        (httpx2.Response(429), ServiceError),
        (httpx2.Response(200, text="<html>"), ServiceError),
        (httpx2.ConnectError("no route"), ServiceError),
        (httpx2.Response(400), RefusedError),
        (httpx2.Response(401), RefusedError),
    ],
)
def test_failures_are_sorted(service, response, kind):
    result, _ = ask(service, response)
    assert type(result) is kind


@pytest.mark.parametrize(
    "body", [{"error": {"code": 502}}, {"choices": [{"error": {"code": 502}}]}, {"choices": []}]
)
def test_a_failure_of_the_model_can_come_with_status_200(body):
    result, _ = ask("model", httpx2.Response(200, json=body))
    assert type(result) is ServiceError


def test_a_used_up_budget_closes_the_service_until_it_refills():
    used_up = httpx2.Response(429, json={"reason": "daily_budget"}, headers={"Retry-After": "3600"})
    result, requests = ask("search", used_up, httpx2.Response(200, json={}))
    assert isinstance(result, UsedUpError)
    assert timedelta(minutes=59) < result.until - datetime.now(UTC) <= timedelta(minutes=60)
    assert len(requests) == 1  # the second question didn't even go out


@pytest.mark.parametrize(
    "response",
    [httpx2.Response(402), httpx2.Response(403, json={"error": "openrouter_key_limit"})],
)
def test_the_limit_of_the_model_key_refills_at_midnight(response):
    result, _ = ask("model", response)
    assert isinstance(result, UsedUpError)
    assert (result.until.hour, result.until.minute) == (0, 0)


@pytest.mark.parametrize("service", ["search", "model"])
def test_no_error_repeats_a_key(service):
    for response in (httpx2.Response(401, text=f"bad key {KEY}"), httpx2.ConnectError(KEY)):
        error, _ = ask(service, response)
        assert KEY not in str(error)
        assert KEY not in "".join(traceback.format_exception_only(error))
