"""The two models that compare texts: what is sent, and which answers are errors."""

import asyncio

import pytest

from evals.stand_ins import StandIns
from evidence_engine.records import Step
from evidence_engine.services.embed import embed
from evidence_engine.services.interface import ServiceError
from evidence_engine.services.rerank import rerank
from tests.fakes import OwnFakes

TEXTS = ["a cat", "a dog", "a boat"]


def numbers(*rows, **other):
    data = [{"index": n, "embedding": row} for n, row in rows]
    return {"data": data, "usage": {"prompt_tokens": 9, "cost": 0.002}} | other


def scores(*rows, **other):
    results = [{"index": n, "relevance_score": score} for n, score in rows]
    return {"results": results, "usage": {"total_tokens": 9, "cost": 0.002}} | other


def ask(what, answer):
    """One call. Returns the result or the error, the body that was sent, and the step."""
    services, step = OwnFakes(embed=[answer], rerank=[answer]), Step(name="search")
    more = {"model": "a/model", "step": step, "services": services}
    call = embed(TEXTS, **more) if what is embed else rerank("a pet?", TEXTS, 2, **more)
    try:
        result = asyncio.run(call)
    except ServiceError as error:
        result = str(error)
    return result, services.asked[0][1], step


def test_each_text_gets_its_own_numbers_in_whatever_order_they_come():
    result, body, _ = ask(embed, numbers((2, [0.3]), (0, [0.1]), (1, [0.2])))
    assert result == [[0.1], [0.2], [0.3]]
    assert (body["model"], body["input"]) == ("a/model", TEXTS)


def test_the_best_texts_stand_first_with_their_scores():
    result, body, _ = ask(rerank, scores((1, 0.4), (0, 0.9), (2, 0.1)))
    assert result == [(0, 0.9), (1, 0.4)]  # also if it sends more than we wanted
    assert (body["query"], body["documents"], body["top_n"]) == ("a pet?", TEXTS, 2)


@pytest.mark.parametrize(
    ("what", "answer"), [(embed, numbers(*[(n, [0.1]) for n in range(3)])), (rerank, scores())]
)
def test_only_hosts_that_dont_keep_the_text(what, answer):
    assert ask(what, answer)[1]["provider"] == {"data_collection": "deny"}


@pytest.mark.parametrize(
    ("what", "answer"),
    [
        (embed, {"error": {"code": 502, "message": "a cat broke it"}}),  # with status 200
        (embed, numbers((0, [0.1]), (1, [0.2]))),  # one is missing
        (embed, numbers((0, [0.1]), (1, [0.2]), (1, [0.3]))),
        (embed, numbers((0, [0.1]), (1, []), (2, [0.3]))),
        (embed, numbers(data=None)),
        (rerank, {"error": {"code": 502, "message": "a cat broke it"}}),
        (rerank, scores((0, 0.9))),
        (rerank, scores((0, 0.9), (0, 0.8))),
        (rerank, scores((0, 0.9), (3, 0.8))),  # there is no such text
        (rerank, scores((0, 0.9), (-1, 0.8))),
        (rerank, scores((0, "very"), (1, 0.8))),
        (rerank, scores(results=None)),
    ],
)
def test_half_an_answer_is_an_error_and_is_paid_all_the_same(what, answer):
    result, _, step = ask(what, answer)
    assert result == f"{what.__name__}: the answer is incomplete"
    paid = (0, 0.0) if "error" in answer else (9, 0.002)
    assert (step.calls, step.tokens_read, step.cost) == (1, *paid)


def test_two_texts_are_enough_when_more_are_wanted():
    services, step = OwnFakes(), Step(name="reorder")
    best = asyncio.run(
        rerank("a dog?", TEXTS[:2], 8, model="a/model", step=step, services=services)
    )
    assert [n for n, _ in best] == [1, 0]


def test_the_stand_ins_know_words_and_nothing_else():
    """The tests of the search rely on it: shared words make two texts close to each other."""
    question, near, far = (
        row["embedding"]
        for row in asyncio.run(
            StandIns().embed({"input": ["Who pays for a lost key?", "Lost keys", "The garden"]})
        )["data"]
    )
    close = [sum(a * b for a, b in zip(question, text, strict=True)) for text in (near, far)]
    assert close[0] > 0.5 > 0.1 > close[1]
