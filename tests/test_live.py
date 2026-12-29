"""The live services: which failure is which, one request for one question, and no key anywhere.

The search gets a fake network. LangChain's client opens connections of its own, so the model gets a
pretend provider on this laptop.
"""

import asyncio
import os
import subprocess
import sys
import traceback
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from pydantic import SecretStr

from evidence_engine import pipeline
from evidence_engine.records import Run
from evidence_engine.services import live
from evidence_engine.services.interface import RefusedError, ServiceError, UsedUpError
from evidence_engine.services.live import LiveServices
from evidence_engine.settings import Settings
from tests.fakes import Provider, one_paper, reply, whole

KEY = "sk-or-v1-secret"
QUESTION = {"model": "a/model", "messages": [{"role": "user", "content": "moon"}]}


def ask(service, *responses, question=QUESTION):
    """Send one request for each response. Returns the last result and all requests."""
    requests, left = [], list(responses)

    def network(request):
        requests.append(request)
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def go(url):
        settings = Settings(
            openrouter_api_key=SecretStr(KEY), openalex_api_key=SecretStr(KEY), openrouter_url=url
        )
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(network)) as client:
            services = LiveServices(client, settings)
            for _ in responses:
                try:
                    if service == "search":
                        result = await services.search({"q": "moon"})
                    else:
                        result = await services.model("judge", question)
                except ServiceError as error:
                    result = error
            return result

    with Provider(*responses) as provider:
        result = asyncio.run(go(provider.url))
        return result, requests if service == "search" else provider.asked


def good(answer="{}", **more):
    return httpx2.Response(200, json=whole(reply(answer, **more)))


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
    """And none is repeated here, although two libraries stand between us and the model that would
    like to. The first one, told not to, leaves it to the second, for up to an hour."""
    result, requests = ask(service, response)
    assert type(result) is kind
    assert result.again == (kind is ServiceError)
    assert len(requests) == 1


HALF = whole(reply("half a", finish="error"))


@pytest.mark.parametrize(
    "body", [{"error": {"code": 502}}, HALF, whole(reply("{}")) | {"choices": []}]
)
def test_a_failure_of_the_model_can_come_with_status_200(body):
    result, _ = ask("model", httpx2.Response(200, json=body))
    assert type(result) is ServiceError


def test_the_model_gets_exactly_what_our_code_has_built():
    """The saved answers of the evals belong to exactly these requests."""
    services = one_paper()

    async def run():
        async for _ in pipeline.answer(Run(text="Tea helps", release="r", model="a/m"), services):
            pass

    asyncio.run(run())
    for step in ("query", "judge"):
        [ours] = [body for name, body in services.asked if name == step]
        _, [request] = ask("model", good(), question=ours)
        assert request.path == "/v1/chat/completions"
        assert request.body == ours | {"stream": False}  # what is so anyway
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        assert not {"http-referer", "x-title"} & {name.lower() for name in request.headers}


def test_what_comes_back_is_the_text_and_what_it_took():
    result, _ = ask("model", good("half", finish="length", cost=0.004))
    assert result == reply("half", finish="length", cost=0.004)
    nothing = whole(reply("")) | {"usage": None}  # some hosts don't say what it took
    result, _ = ask("model", httpx2.Response(200, json=nothing))
    assert result["usage"] == {"prompt_tokens": 0, "completion_tokens": 0, "cost": None}


def test_only_our_own_limit_cuts_a_slow_model_off(monkeypatch):
    """Without one of ours, the library would give up after 5 seconds."""
    result, _ = ask("model", good(), 0.3)
    assert result == reply("{}")
    monkeypatch.setattr(live, "MOST_TIME", 100)
    result, _ = ask("model", good(), 0.3)
    assert str(result) == "model: ReadTimeout"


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
    result, requests = ask("model", response, good())
    assert isinstance(result, UsedUpError)
    assert (result.until.hour, result.until.minute) == (0, 0)
    assert len(requests) == 1


@pytest.mark.parametrize("service", ["search", "model"])
def test_no_error_repeats_a_key_or_a_question(service):
    """Not even in its cause: whatever is logged with an error, its cause comes along."""
    told = f"bad key {KEY} in: moon"
    for response in (httpx2.Response(401, text=told), httpx2.ConnectError(told)):
        error, _ = ask(service, response)
        whole_story = "".join(traceback.format_exception(error))
        assert "moon" not in str(error)
        assert KEY not in whole_story
        assert "bad key" not in whole_story


def test_the_first_visitor_doesnt_wait_for_the_library():
    """Without our import it loads 187 modules at its first call. In a program of its own, because
    here they are loaded already."""
    code = """
import asyncio, sys
import httpx2
from evidence_engine import api
from evidence_engine.services.live import LiveServices
from evidence_engine.settings import Settings

async def ask():
    async with httpx2.AsyncClient() as client:
        settings = Settings(openrouter_api_key="any", openrouter_url=sys.argv[1])
        services = LiveServices(client, settings)
        before = len(sys.modules)
        await services.model("judge", {"messages": [{"role": "user", "content": "moon"}]})
        print(len(sys.modules) - before)

asyncio.run(ask())
"""
    with Provider(good()) as provider:
        done = subprocess.run(
            [sys.executable, "-c", code, provider.url], capture_output=True, text=True
        )
    assert done.returncode == 0, done.stderr
    assert int(done.stdout) < 40


def test_nothing_goes_to_langsmith_because_of_a_variable_in_the_shell():
    """In a program of its own, because the library reads such variables only once."""
    code = """
import asyncio
from evidence_engine import pipeline
from evidence_engine.records import Run
from langsmith.run_trees import get_cached_client
from tests.fakes import one_paper

async def ask():
    async for event in pipeline.answer(Run(text="Tea", release="r", model="m"), one_paper()):
        last = event
    print(type(last).__name__)

asyncio.run(ask())
get_cached_client().flush()
"""
    with Provider(httpx2.Response(200, json={})) as pretend:
        given = {
            "LANGSMITH_TRACING": "true",
            "LANGCHAIN_TRACING_V2": "true",
            "LANGSMITH_API_KEY": "any",
            "LANGSMITH_ENDPOINT": pretend.url,
        }
        done = subprocess.run(
            [sys.executable, "-c", code], env=os.environ | given, capture_output=True, text=True
        )
        assert (done.stdout, done.returncode) == ("Answer\n", 0), done.stderr
        assert pretend.asked == []
