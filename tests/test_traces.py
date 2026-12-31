"""What leaves for LangSmith. A pretend one on this laptop looks at everything that arrives."""

import asyncio
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import UUID

import httpx2
import pytest

from evals import load
from evidence_engine import pipeline
from evidence_engine.api import create_app
from evidence_engine.records import Run, Step
from evidence_engine.services import traces
from evidence_engine.services.interface import Json, ServiceError
from evidence_engine.services.saved import ALL_STEPS
from evidence_engine.services.traces import Traces, trace
from evidence_engine.settings import get_settings
from evidence_engine.steps.limit import VisitorLimit
from tests.fakes import FakeServices, OwnFakes, Provider, found, reply, visit, whole, work
from tests.test_api import ask, events, log, talk
from tests.test_documents import folder  # noqa: F401 - a fixture
from tests.test_documents import run as tell  # noqa: F401 - a fixture

KEY = "lsv2-secret"
TAKEN = httpx2.Response(202, json={"message": "Runs batch ingested"})
WORD = "Zebedee"  # stands in all that the visitor wrote, and in all that was made from it
QUESTION = f"{WORD}'s headaches come from tea"
RESULT = f"Without tea, the headaches of {WORD} went away within three days"

# What the real one takes: its published interface, read on 30 December 2026.
FIELDS = set(
    "id trace_id parent_run_id dotted_order session_name name run_type start_time end_time inputs "
    "outputs error extra".split()
)
# Every text that may leave. Whoever adds one has to add it here, too, and thinks about it once.
OURS = set(
    "limit query search prepare judge check question claim model code chain llm retriever chat "
    "openrouter dev evidence-engine-dev Supported search_down no_answer broken".split()
) | {
    "Not enough evidence",
    "model: HTTP 502",
    "search: HTTP 503",
    "judge: the form is broken",
    "query: the search can't read what the model wrote",
}


class LangSmith(Provider):
    """A pretend one. It's as strict as the real one, and stricter about what it gets to read."""

    def traces(self) -> list[list[Json]]:
        assert {(asked.path, asked.headers["x-api-key"]) for asked in self.asked} <= {
            ("/v1/api/v1/runs/batch", KEY)
        }
        assert WORD.lower() not in json.dumps([asked[1:] for asked in self.asked]).lower()
        found = [asked.body["post"] for asked in self.asked]
        for lines in found:
            fits(lines)
        return found


def fits(lines: list[Json]) -> None:
    question = lines[0]
    for line in lines:
        assert line.keys() <= FIELDS
        assert UUID(line["id"]).version == 7  # its documentation asks for this kind
        assert line["trace_id"] == question["id"]
        times = [question["start_time"], line["start_time"], line["end_time"], question["end_time"]]
        assert times == sorted(times)
        began = datetime.fromisoformat(line["start_time"])
        above = "" if line is question else f"{question['dotted_order']}."
        assert line["dotted_order"] == f"{above}{began:%Y%m%dT%H%M%S%fZ}{line['id']}"
        assert line.get("parent_run_id") == (None if line is question else question["id"])
    assert len({line["id"] for line in lines}) == len(lines)


def texts(part: Any) -> Iterator[str]:
    """Every text in there, except the names of the fields."""
    if isinstance(part, str):
        yield part
    elif isinstance(part, dict | list):
        for one in part.values() if isinstance(part, dict) else part:
            yield from texts(one)


@pytest.fixture
def smith(monkeypatch):
    """A pretend LangSmith, and settings with a key for it."""
    monkeypatch.setattr("random.uniform", lambda low, high: 0)  # no long pause before a repeat
    with LangSmith(TAKEN) as server:
        monkeypatch.setenv("LANGSMITH_API_KEY", KEY)
        monkeypatch.setenv("LANGSMITH_ENDPOINT", server.url)
        yield server


def about_it(**other):
    """A question whose every text gives the visitor away: also the papers and the answer."""
    form = {
        "papers": [
            {"n": 1, "stance": "supports", "quote": RESULT},
            {"n": 2, "stance": "contradicts", "quote": f"{WORD} drinks tea and feels fine"},
        ],
        "answer": [
            {"text": f"{WORD} feels better without tea.", "papers": [1]},
            {"text": f"{WORD} feels fine.", "papers": [2]},
        ],
    }
    works = [
        work(1, f"{RESULT}.", title=f"Tea and {WORD}"),
        work(2, f"We asked {WORD}.", title=f"{WORD} once more"),
        work(3, title=f"{WORD} was wrong", is_retracted=True),
        work(4, title=f"The numbers of {WORD}", type="dataset"),
    ]
    answers: dict[str, list[Json | Exception]] = {
        "query": [reply({"kind": "claim", "query": f'"{WORD}" AND tea'})],
        "search": [found(*works)],
        "judge": [reply(form)],
    }
    return FakeServices(**(answers | other))


def test_a_question_becomes_a_tree_of_its_steps(smith):
    [response] = talk(create_app(about_it()), ask(QUESTION))
    [[question, *steps]] = smith.traces()
    assert (question["name"], question["run_type"]) == ("question", "chain")
    assert question["inputs"] == {"characters": len(QUESTION)}
    counted = {"label": "Supported", "supports": 1, "contradicts": 0, "sentences": 1}
    assert question["outputs"] == counted
    about = question["extra"]["metadata"]
    assert about["request_id"] == events(response)[-1][1]["request_id"]  # leads to our own log
    assert {line["name"]: line["outputs"] for line in steps} == {
        "limit": {},
        "query": {"kind": "claim", "by": "model"},
        "search": {"found": 4, "incomplete": False},
        "prepare": {"kept": 2, "retracted": 1, "left_out": {"not a paper": 1}},
        "judge": {"supports": 1, "contradicts": 1, "sentences": 2},
        "check": {
            "quotes": 1,
            "sentences": 1,
            "refused": {
                "the quote isn't in this paper's abstract": 1,
                "no checked quote behind it": 1,
            },
        },
    }
    assert not any("error" in line for line in (question, *steps))


def test_each_line_says_what_it_took(smith):
    talk(create_app(about_it()), ask(QUESTION))
    [[_, *steps]] = smith.traces()
    took = {line["name"]: line["extra"]["metadata"] for line in steps}
    assert took["judge"] == {
        "calls": 1,
        "ls_provider": "openrouter",
        "ls_model_name": get_settings().model,
        "ls_model_type": "chat",
        "usage_metadata": {
            "total_cost": 0.001,  # what the provider says, not what LangSmith would guess
            "input_tokens": 100,
            "output_tokens": 10,
            "total_tokens": 110,
        },
    }
    assert took["search"]["usage_metadata"] == {"total_cost": 0.002}  # OpenAlex has a price, too
    kinds = {line["name"]: line["run_type"] for line in steps}
    assert (kinds["query"], kinds["search"], kinds["check"]) == ("llm", "retriever", "chain")


@pytest.mark.parametrize(
    "other",
    [
        {},
        {"query": [ServiceError("model: HTTP 502")]},  # then our code takes the visitor's words
        {"query": [reply({"kind": "claim", "query": f"({WORD}"})]},
        {"search": [ServiceError("search: HTTP 503")]},
        {"judge": [reply({"papers": WORD})]},
        {"judge": [KeyError(QUESTION)]},  # a bug of ours
    ],
)
def test_nothing_shows_what_the_visitor_wrote(smith, other):
    talk(create_app(about_it(**other)), ask(QUESTION))
    [lines] = smith.traces()
    known = OURS | {get_settings().model, lines[0]["extra"]["metadata"]["request_id"]}
    seen = {
        text
        for line in lines
        for field in line.keys() & {"name", "run_type", "session_name", "outputs", "error", "extra"}
        for text in texts(line[field])
    }
    assert seen <= known


OWN = set(
    "limit search reorder answer check chain llm retriever chat openrouter dev no_answer".split()
) | {
    *("evidence-engine-dev", "question to own documents"),
    *("rerank: HTTP 503", "model: HTTP 502"),
}


@pytest.mark.parametrize(
    ("models", "wrong"),
    [
        ({}, []),
        ({"rerank": [ServiceError("rerank: HTTP 503")]}, ["reorder"]),  # and it goes on
        (
            {"answer": [ServiceError("model: HTTP 502")]},
            ["question to own documents", "answer"],
        ),
    ],
)
def test_a_question_to_own_documents_leaves_its_numbers_only(smith, tell, models, wrong):  # noqa: F811
    secret = f"{WORD} pays for a new lock. The landlord pays for the rest.".encode()

    async def story(ada, _):
        project = await ada.project(f"The flat of {WORD}")
        await ada.upload(project, secret, f"{WORD}.txt")
        return events(await ada.ask(project, f"Does {WORD} pay for a lock?"))

    heard = tell(story, models=OwnFakes(**models))
    assert WORD in json.dumps(heard)  # the page sees it, and LangSmith doesn't (traces())
    [lines] = smith.traces()
    question, *steps = lines
    assert [line["name"] for line in steps] == ["limit", "search", "reorder", "answer"] + (
        [] if "answer" in models else ["check"]
    )
    assert question["extra"]["metadata"]["request_id"] == heard[-1][1]["request_id"]
    assert steps[1]["outputs"] == {
        **{"passages": 1, "by_words": 1, "by_meaning": 1, "documents": 1}
    }
    assert [line["name"] for line in lines if "error" in line] == wrong
    settings = get_settings()
    known = OWN | {settings.model, settings.embedding_model, settings.rerank_model}
    known |= {question["extra"]["metadata"]["request_id"]}
    fields = {"name", "run_type", "session_name", "outputs", "error", "extra"}
    seen = {text for line in lines for field in line.keys() & fields for text in texts(line[field])}
    assert seen <= known


def test_whatever_the_shell_says_only_our_own_trace_leaves(smith, tmp_path):
    """LangChain sends everything as soon as one variable asks for it. With inputs and outputs
    hidden, an error would still bring the question along, because the provider repeats it here.
    In a program of its own, because the library reads such variables only once."""
    code = """
import sys
from evidence_engine.api import create_app
from evidence_engine.services import live
from langsmith.run_trees import get_cached_client
from tests.test_api import ask, events, talk

live.OPENALEX, question = sys.argv[1:]
[response] = talk(create_app(), ask(question))
print("It ended with", events(response)[-1][1]["reason"])
get_cached_client().flush()
"""
    query = httpx2.Response(200, json=whole(reply({"kind": "claim", "query": f'"{WORD}"'})))
    papers = httpx2.Response(200, json=found(work(1, f"{RESULT}.")))
    failed = httpx2.Response(500, json={"error": {"message": f"can't read: {QUESTION}"}})
    with Provider(query, papers, failed) as provider:
        given = {
            "LANGSMITH_TRACING": "true",
            "LANGCHAIN_TRACING_V2": "true",
            "OPENROUTER_API_KEY": "any",
            "OPENROUTER_URL": provider.url,
            "PYTHONPATH": os.pathsep.join(sys.path),  # the same code as here
        }
        done = subprocess.run(
            [sys.executable, "-c", code, provider.url, QUESTION],
            cwd=tmp_path,  # without the developer's own .env
            env=os.environ | given,
            capture_output=True,
            text=True,
        )
        assert done.returncode == 0, done.stderr
        assert "It ended with no_answer\n" in done.stdout
        assert WORD in json.dumps([asked.body for asked in provider.asked if asked.body])
    smith.asked = [asked for asked in smith.asked if asked.body]  # flush() asks for its version
    [lines] = smith.traces()
    assert [line["name"] for line in lines if "error" in line] == ["question", "judge"]


def a_record():
    run = Run(text=QUESTION, release="dev", model="a/model")
    took = {"limit": 0.0, "query": 1.5, "search": 2.0}
    run.steps = [Step(name=name, seconds=seconds) for name, seconds in took.items()]
    return run


def test_each_step_begins_where_the_last_one_ended():
    """Or the picture of a slow question would say that everything ran at once."""
    run = a_record()
    lines = trace(run, "any")
    fits(lines)
    began = [datetime.fromisoformat(line["start_time"]) - run.time for line in lines]
    assert [after.total_seconds() for after in began] == [0, 0, 0, 1.5]


def a_run(**answers):
    """The trace of one question, without the API around it."""
    run = Run(text=QUESTION, release="dev", model="a/model")

    async def go():
        async for _ in pipeline.answer(run, about_it(**answers)):
            pass

    asyncio.run(go())
    lines = {line["name"]: line for line in trace(run, "any")}
    fits(list(lines.values()))
    return lines


def test_an_error_stands_where_it_happened_and_a_repeat_is_none(monkeypatch):
    monkeypatch.setattr("random.uniform", lambda low, high: 0)
    down = ServiceError("search: HTTP 503")

    lines = a_run(search=[down])
    assert lines["question"]["error"] == "search_down"
    assert lines["search"]["error"] == "search: HTTP 503"
    assert "error" not in lines["query"]

    lines = a_run(search=[down, about_it()._answers["search"][0]])
    assert not any("error" in line for line in lines.values())
    assert lines["search"]["extra"]["metadata"]["repeated_because"] == "search: HTTP 503"

    # Without the model's query, our code writes one: the step failed, and the question didn't.
    lines = a_run(query=[ServiceError("model: HTTP 502")])
    assert lines["query"]["error"] == "model: HTTP 502"
    assert "error" not in lines["question"]


@pytest.mark.parametrize(
    ("trouble", "why"),
    [
        (httpx2.Response(429), "HTTP 429"),  # the free traces of this month are used up
        (httpx2.Response(401), "HTTP 401"),
        (httpx2.ConnectError("it hangs up"), "RemoteProtocolError"),
        (0.5, "TimeoutError"),
    ],
)
def test_trouble_at_langsmith_costs_a_trace_and_no_answer(smith, monkeypatch, capsys, trouble, why):
    monkeypatch.setattr(traces, "MOST_TIME", 0.1)
    smith.answers = (trouble, TAKEN)
    responses = talk(create_app(about_it()), ask(QUESTION), ask(QUESTION))
    assert [events(response)[-1][0] for response in responses] == ["answer", "answer"]
    lines = log(capsys)
    [line] = [line for line in lines if line["message"] == "no trace"]
    assert (line["severity"], line["why"]) == ("WARNING", why)
    assert KEY not in json.dumps(lines)
    assert len(smith.asked) == 1  # for a while, nobody waits for it any more


def test_many_failures_at_once_are_one_line(smith, monkeypatch, caplog):
    monkeypatch.setattr(traces, "MOST_TIME", 0.1)
    smith.answers = (0.5,)

    async def go():
        async with httpx2.AsyncClient() as client:
            sender = Traces(client, get_settings())
            await asyncio.gather(*(sender.send(a_record()) for _ in range(5)))

    asyncio.run(go())
    assert len(smith.asked) == 5
    assert [record.message for record in caplog.records] == ["no trace"]


def test_after_a_while_it_tries_again(smith, monkeypatch):
    monkeypatch.setattr(traces, "PAUSE", 0)
    smith.answers = (httpx2.Response(500), TAKEN)
    talk(create_app(about_it()), ask(QUESTION), ask(QUESTION))
    assert len(smith.traces()) == 2


def test_a_key_with_a_slip_in_it_doesnt_get_into_the_log(smith, monkeypatch, capsys):
    """The error of the library beneath repeats the whole header."""
    monkeypatch.setenv("LANGSMITH_API_KEY", f"{KEY}\nLOG_LEVEL=INFO")
    [response] = talk(create_app(about_it()), ask(QUESTION))
    assert events(response)[-1][0] == "answer"
    lines = log(capsys)
    assert [line["why"] for line in lines if line["message"] == "no trace"] == [
        "LocalProtocolError"
    ]
    assert KEY not in json.dumps(lines)


def test_the_answer_is_there_first_and_the_request_waits_for_the_trace(smith):
    """After the request has ended, Cloud Run takes the processor away."""
    smith.answers = (0.3, TAKEN)
    came = dict(asyncio.run(visit(create_app(about_it()), QUESTION)))
    assert came["end"] - came["answer"] > 0.3
    assert len(smith.traces()) == 1


def test_a_visitor_who_leaves_early_has_a_trace_too(smith, capsys):
    """Whoever wants to know why people leave needs exactly these."""
    smith.answers = (0.3, TAKEN)
    services = about_it()
    quick = services.model

    async def slow(step, body):
        await asyncio.sleep(9 if step == "judge" else 0)
        return await quick(step, body)

    services.model = slow
    asyncio.run(visit(create_app(services), QUESTION, leaves_at="papers"))
    [[question, *steps]] = smith.traces()
    assert question["extra"]["metadata"]["left"] is True
    assert question["outputs"]["label"] is None
    assert [line["name"] for line in steps] == ["limit", "query", "search", "prepare", "judge"]
    assert not any("error" in line for line in (question, *steps))
    assert not [line for line in log(capsys) if line["message"] == "no trace"]  # it wasn't cut off


def test_a_question_that_is_turned_away_has_none(smith):
    """A flood of them would use up the traces of the month."""
    talk(create_app(about_it(), VisitorLimit(at_once=1)), ask(" "), ask("x" * 501), ask(), ask())
    assert len(smith.traces()) == 1


def test_without_a_key_nothing_leaves(smith, monkeypatch):
    monkeypatch.delenv("LANGSMITH_API_KEY")
    [response] = talk(create_app(about_it()), ask(QUESTION))
    assert events(response)[-1][0] == "answer"
    assert smith.asked == []


def test_a_load_test_loads_nobody_elses_machine(smith):
    result = asyncio.run(load.main(2, dict.fromkeys(ALL_STEPS, 0.0)))
    assert result["answered"] == 2
    assert smith.asked == []
