"""The API as a browser sees it: a stream of events, limits, and nothing private in the log."""

import asyncio
import json

import httpx2
import pytest

from evidence_engine.api import create_app
from evidence_engine.records import Problem
from evidence_engine.steps.limit import VisitorLimit
from tests.fakes import one_paper, reply, visit


def talk(app, *requests):
    """Send the requests one after the other. Returns the responses."""

    async def go():
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            return [await client.request(*args, **more) for args, more in requests]

    return asyncio.run(go())


def ask(text="Power posing raises testosterone", **headers):
    return ("POST", "/v1/ask"), {"json": {"text": text}, "headers": headers}


def events(response):
    parts = [p.split("\n") for p in response.text.strip().split("\n\n")]
    read = [dict(line.split(": ", 1) for line in p if not line.startswith(":")) for p in parts]
    return [(e["event"], json.loads(e["data"])) for e in read if e]


def test_the_stream_brings_the_papers_and_then_the_answer():
    [response] = talk(create_app(one_paper()), ask())
    assert response.headers["content-type"].startswith("text/event-stream")
    names = [name for name, _ in events(response)]
    assert names == ["step", "step", "step", "step", "papers", "step", "step", "answer"]
    assert events(response)[0][1]["name"] == "limit"
    papers, answer = (dict(events(response))[name] for name in ("papers", "answer"))
    assert papers["papers"][0]["link"] == "https://doi.org/10.5555/1"
    assert answer["label"] == "Contradicted"
    assert papers["request_id"] == answer["request_id"]


@pytest.mark.parametrize(("text", "reason"), [("  ", "empty"), ("x" * 501, "too_long")])
def test_a_text_that_cant_be_answered_costs_nothing(text, reason):
    services = one_paper()
    [response] = talk(create_app(services), ask(text))
    [(_, step), (_, problem)] = events(response)
    assert (step["name"], problem["reason"]) == ("limit", reason)
    assert services.asked == []


def test_a_visitor_who_asks_too_often_waits_and_the_others_dont():
    app = create_app(one_paper(), VisitorLimit(at_once=1))
    mine = {"X-Forwarded-For": "1.1.1.1"}
    # The first part of this header is invented by the sender: it must not open the door again.
    mine_again = {"X-Forwarded-For": "9.9.9.9, 1.1.1.1"}
    responses = talk(app, ask(**mine), ask(**mine_again), ask(**{"X-Forwarded-For": "2.2.2.2"}))
    kinds = [events(r)[-1] for r in responses]
    assert [name for name, _ in kinds] == ["answer", "problem", "answer"]
    assert kinds[1][1]["reason"] == "slow_down"
    assert kinds[1][1]["until"]


def log(capsys):
    """What Cloud Logging would get: one JSON object a line."""
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_a_bug_gives_the_visitor_a_sentence_and_us_the_traceback(capsys):
    services = one_paper(search=[KeyError("a bug of ours")])
    [response] = talk(create_app(services), ask())
    assert events(response)[-1][1]["reason"] == "broken"
    assert "a bug of ours" not in response.text
    [error] = [line for line in log(capsys) if line["severity"] == "ERROR"]
    assert "a bug of ours" in error["exception"]
    assert error["request_id"] == events(response)[-1][1]["request_id"]


def test_what_cant_be_sent_ends_with_a_sentence_and_a_record_too(monkeypatch, capsys):
    """Half an emoji is a text for Python, and nobody can send it."""

    async def odd(run, services):
        run.query = "half \ud83d"
        yield Problem(request_id=run.query, reason="no_answer")

    monkeypatch.setattr("evidence_engine.api.answer", odd)
    [response] = talk(create_app(one_paper()), ask())
    assert events(response)[-1][1]["reason"] == "broken"
    [record] = [x["run"] for x in log(capsys) if x["logger"] == "evidence_engine.request"]
    assert (record["query"], record["problem"]) == ("half \ud83d", "broken")


@pytest.mark.parametrize("body", [r'{"text": "half \ud83d"}', '{"text": NaN}'])
def test_a_request_that_nobody_can_read_is_refused_and_isnt_our_mistake(body):
    sent = {"content": body, "headers": {"Content-Type": "application/json"}}
    [response] = talk(create_app(one_paper()), (("POST", "/v1/ask"), sent))
    assert response.status_code == 422


def test_every_request_leaves_one_record_without_the_visitors_address(capsys):
    talk(create_app(one_paper()), ask(**{"X-Forwarded-For": "1.2.3.4"}))
    lines = log(capsys)
    [record] = [line["run"] for line in lines if line["logger"] == "evidence_engine.request"]
    assert (record["label"], record["left"]) == ("Contradicted", False)
    assert "1.2.3.4" not in json.dumps(lines)


def test_what_the_model_wrote_never_gets_into_the_log_with_an_error(capsys):
    """It can hold sentences from abstracts, and we may not keep those."""
    services = one_paper(judge=[reply('{"papers": "a sentence from an abstract"}')])
    [response] = talk(create_app(services), ask())
    assert events(response)[-1][1]["reason"] == "no_answer"
    assert services.times("judge") == 2
    lines = json.dumps(log(capsys))
    assert "judge: the form is broken" in lines
    assert "a sentence from an abstract" not in lines


def report(visitor="1.1.1.1", **other):
    """Somebody says that an answer is wrong."""
    body = {"request_id": "0123456789ab", "reason": "wrong_side"} | other
    return ("POST", "/v1/wrong"), {"json": body, "headers": {"X-Forwarded-For": visitor}}


def test_a_report_leaves_the_number_and_the_reason_and_nothing_else(capsys):
    [response] = talk(create_app(one_paper()), report())
    assert (response.status_code, response.content) == (204, b"")
    lines = log(capsys)
    [line] = [line for line in lines if line["logger"] == "evidence_engine.report"]
    assert line["report"] == {"request_id": "0123456789ab", "reason": "wrong_side"}
    assert "1.1.1.1" not in json.dumps(lines)


@pytest.mark.parametrize(
    "other",
    [
        {"reason": "I know better"},
        {"request_id": "my name is"},
        {"request_id": "a" * 41},
        {"request_id": ""},
        {"text": "my name is"},
    ],
)
def test_a_report_has_no_room_for_a_text(capsys, other):
    [response] = talk(create_app(one_paper()), report(**other))
    assert response.status_code == 422
    assert "my name is" not in json.dumps(log(capsys))


def test_a_report_never_costs_a_question_and_a_flood_of_them_ends():
    app = create_app(one_paper(), VisitorLimit(at_once=1))
    sent = [*[report()] * 6, report(visitor="2.2.2.2"), ask(**{"X-Forwarded-For": "1.1.1.1"})]
    *reports, asked = talk(app, *sent)
    assert [response.status_code for response in reports] == [204] * 5 + [429, 204]
    assert events(asked)[-1][0] == "answer"


def test_the_record_says_that_the_visitor_left(capsys):
    services = one_paper()
    quick = services.model

    async def slow(step, body):
        await asyncio.sleep(9 if step == "judge" else 0)
        return await quick(step, body)

    services.model = slow
    asyncio.run(visit(create_app(services), "Tea helps", leaves_at="papers"))
    [record] = [x["run"] for x in log(capsys) if x["logger"] == "evidence_engine.request"]
    assert (record["left"], record["problem"], record["label"]) == (True, None, None)


def test_health_and_the_only_page_that_may_ask():
    preflight = {"Access-Control-Request-Method": "POST"}
    good, bad = {"Origin": "http://localhost:3000"}, {"Origin": "https://evil.example"}
    health, ours, theirs = talk(
        create_app(one_paper()),
        (("GET", "/health"), {}),
        (("OPTIONS", "/v1/ask"), {"headers": good | preflight}),
        (("OPTIONS", "/v1/ask"), {"headers": bad | preflight}),
    )
    assert (health.status_code, health.text) == (200, "ok")
    assert ours.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in theirs.headers
