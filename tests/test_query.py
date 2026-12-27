"""Step 2: a good query from the model, or our own simple one."""

import asyncio

import pytest

from evidence_engine.records import Step
from evidence_engine.services.interface import ServiceError
from evidence_engine.steps.query import by_code, by_model, is_good, shorten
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


@pytest.mark.parametrize(
    ("wrote", "sent"),
    [
        # What the model wrote for "Does free will exist?" on 27 December 2026: six operators. Our
        # code threw it away and searched for `free OR exist`: 6.6 million papers.
        (
            '("free will" OR "free choice" OR "libertarian free will") AND '
            '(determinism OR neuroscience OR "causal" OR "moral responsibility")',
            '("free will" OR "free choice" OR "libertarian free will") AND '
            '(determinism OR neuroscience OR "causal")',
        ),
        # And for "Listening to Bengali jazz makes tomato plants immune to rust": eight.
        (
            '("tomato" OR "Solanum lycopersicum") AND ("rust" OR "fungal disease" OR '
            '"plant immunity") AND ("music" OR "sound" OR "acoustic" OR "auditory")',
            '("tomato" OR "Solanum lycopersicum") AND ("rust" OR "fungal disease") AND '
            '("music" OR "sound")',
        ),
        ("moon AND (water OR ice)", "moon AND (water OR ice)"),  # short enough: stays as it is
        ("a OR b OR c OR d OR e OR f OR g", "a OR b OR c OR d OR e OR f OR g"),  # no group to cut
    ],
)
def test_a_query_that_is_too_long_loses_its_last_synonyms(wrote, sent):
    assert shorten(wrote) == sent


def test_the_shortened_query_is_the_one_we_use():
    wrote = "(a OR b OR c OR d) AND (e OR f OR g)"
    services = FakeServices(query=[reply({"kind": "question", "query": wrote})])
    ours = asyncio.run(by_model("Does it?", "a/model", Step(name="query"), services))
    assert (ours.text, ours.by) == ("(a OR b OR c) AND (e OR f OR g)", "model")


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
