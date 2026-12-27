"""Step 2: a good query from the model, or our own simple one."""

import asyncio

import pytest

from evidence_engine.records import Step
from evidence_engine.services.interface import ServiceError
from evidence_engine.steps.query import by_code, by_model, is_good
from tests.fakes import FakeServices, reply


@pytest.mark.parametrize(
    "query",
    [
        '("power posing" OR "power poses") AND (testosterone OR hormones)',
        "ganymede",
        '"a term (with brackets)" AND moon',
    ],
)
def test_good_queries(query):
    assert is_good(query)


@pytest.mark.parametrize(
    "query",
    [
        "",
        "x" * 301,
        "sleep*",  # signs that the search refuses
        '"open quote AND moon',
        "(open AND moon",
        ")wrong( AND moon",
        "a OR b OR c OR d OR e OR f OR g",  # six operators: slower, and refused sooner
    ],
)
def test_bad_queries(query):
    assert not is_good(query)


def test_a_query_that_the_search_cant_read_is_an_error():
    services = FakeServices(query=[reply({"kind": "claim", "query": "(moon"})])
    with pytest.raises(ServiceError):
        asyncio.run(by_model("The moon is hollow", "a/model", Step(name="query"), services))


@pytest.mark.parametrize(
    ("text", "kind", "query"),
    [
        ("Vitamin C prevents colds", "claim", "vitamin OR prevents OR colds"),
        ("What causes fast radio bursts?", "question", "fast OR radio OR bursts"),
        ("Is it?", "question", "is it"),  # nothing left: all words, without the signs
    ],
)
def test_the_query_by_code(text, kind, query):
    ours = by_code(text)
    assert (ours.kind, ours.text, ours.by) == (kind, query, "code")


@pytest.mark.parametrize(
    "text",
    [
        "Everything " + " ".join(f"word{n}" for n in range(50)),
        "Is it?",
        "Is (it*",
        "NOT OR AND NOT OR AND NOT",
        "x" * 500,
    ],
)
def test_the_query_by_code_is_always_one_that_the_search_can_read(text):
    assert is_good(by_code(text).text)
