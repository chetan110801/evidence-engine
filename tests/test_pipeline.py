"""The order, the deadline and the repeats: what a visitor sees when something fails."""

import asyncio
import json
from datetime import UTC, datetime

import pytest

from evidence_engine import pipeline
from evidence_engine.records import Answer, Papers, Problem, Run, StepDone
from evidence_engine.services.interface import RefusedError, ServiceError, UsedUpError
from tests.fakes import found, one_paper, reply, work

MIDNIGHT = datetime(2027, 1, 1, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _no_pauses(monkeypatch):
    monkeypatch.setattr("evidence_engine.pipeline.random.uniform", lambda *_: 0)


def ask_and_watch(services, text="Power posing raises testosterone"):
    """The record, and everything that the page hears."""
    run = Run(text=text, release="test", model="a/model")

    async def collect():
        return [event async for event in pipeline.answer(run, services)]

    return run, asyncio.run(collect())


def ask(services, **more):
    """The same without the steps: what the visitor asked for."""
    run, events = ask_and_watch(services, **more)
    return run, [event for event in events if not isinstance(event, StepDone)]


def test_the_page_hears_of_each_step_when_it_is_done():
    run, events = ask_and_watch(one_paper())
    names = [e.name if isinstance(e, StepDone) else type(e).__name__ for e in events]
    assert names == ["query", "search", "prepare", "Papers", "judge", "check", "Answer"]
    steps = {e.name: e for e in events if isinstance(e, StepDone)}
    assert steps["query"].out["by"] == "model"
    assert (steps["search"].out["found"], steps["prepare"].out["kept"]) == (1, 1)
    assert steps["judge"].out == run.form == {"contradicts": 1, "sentences": 1}
    assert steps["check"].out == {"quotes": 1, "sentences": 1, "refused": []}
    # What the page adds up is what our record says.
    assert sum(step.cost for step in steps.values()) == pytest.approx(run.cost)


def test_a_failed_step_says_why_and_so_does_one_that_needed_the_repeat():
    _, [_, search, problem] = ask_and_watch(one_paper(search=[ServiceError("search: HTTP 500")]))
    assert (search.name, search.problem, search.out) == ("search", "search: HTTP 500", {})
    assert isinstance(problem, Problem)

    good = one_paper()._answers["judge"]
    run, events = ask_and_watch(one_paper(judge=[reply("not a form"), *good]))
    [judge] = [e for e in events if isinstance(e, StepDone) and e.name == "judge"]
    assert (judge.calls, judge.problem) == (2, "judge: the form is broken")
    assert run.steps[3].problem == judge.problem  # and it stays in the record


def test_the_papers_come_first_and_then_the_checked_answer():
    run, [papers, answer] = ask(one_paper())
    assert isinstance(papers, Papers)
    assert [p.n for p in papers.papers] == [1]
    assert isinstance(answer, Answer)
    assert (answer.label, answer.supports, answer.contradicts) == ("Contradicted", 0, 1)
    assert [s.name for s in run.steps] == ["query", "search", "prepare", "judge", "check"]
    assert run.cost == pytest.approx(0.004)  # two model calls and one search


def test_no_abstract_in_the_record_and_none_on_its_way_to_the_page():
    run, events = ask(one_paper())
    for text in (run.model_dump_json(), *(e.model_dump_json() for e in events)):
        assert "word word" not in text


def test_without_the_search_there_is_no_answer_and_the_model_is_not_asked():
    services = one_paper(search=[ServiceError("search: HTTP 500")])
    run, [event] = ask(services)
    assert isinstance(event, Problem)
    assert event.reason == run.problem == "search_down"
    assert services.times("search") == 2  # one repeat
    assert services.times("judge") == 0


def test_without_the_model_the_papers_still_come():
    services = one_paper(judge=[ServiceError("model: HTTP 502")])
    _, [papers, problem] = ask(services)
    assert isinstance(papers, Papers)
    assert problem.reason == "no_answer"
    assert services.times("judge") == 2


def test_one_broken_reply_is_repaired_by_the_repeat_and_both_are_counted():
    good = one_paper()._answers["judge"]
    run, [_, answer] = ask(one_paper(judge=[reply("not a form"), *good]))
    assert answer.label == "Contradicted"
    judge = next(s for s in run.steps if s.name == "judge")
    assert (judge.calls, judge.cost) == (2, 0.002)


@pytest.mark.parametrize("error", [RefusedError("HTTP 400"), UsedUpError("model", MIDNIGHT)])
def test_what_a_repeat_cant_repair_is_not_repeated(error):
    services = one_paper(judge=[error])
    _, [_, problem] = ask(services)
    assert services.times("judge") == 1
    if isinstance(error, UsedUpError):
        assert (problem.reason, problem.until) == ("used_up", MIDNIGHT)


def test_a_failing_query_step_makes_the_answer_worse_but_doesnt_prevent_it():
    services = one_paper(query=[ServiceError("model: HTTP 502")])
    run, [_, answer] = ask(services)
    assert answer.label == "Contradicted"
    assert (run.query_by, services.times("query")) == ("code", 1)


def test_a_step_that_takes_too_long_is_stopped(monkeypatch):
    monkeypatch.setattr(pipeline, "FOR_JUDGE", 0.05)
    services = one_paper()
    quick = services.model

    async def slow(step, body):
        await asyncio.sleep(5 if step == "judge" else 0)
        return await quick(step, body)

    services.model = slow
    run, [_, problem] = ask(services)
    assert problem.reason == "no_answer"
    assert run.seconds < 1


def test_the_deadline_stops_a_step_that_has_time_left(monkeypatch):
    monkeypatch.setattr(pipeline, "DEADLINE", 0.05)  # the search alone could take 6 seconds
    services = one_paper()

    async def slow(params):
        await asyncio.sleep(5)

    services.search = slow
    run, [problem] = ask(services)
    assert problem.reason == "search_down"
    assert run.seconds < 1


def test_no_papers_is_an_answer_and_needs_no_model():
    services = one_paper(search=[found()])
    _, [papers, answer] = ask(services)
    assert papers.papers == []
    assert (answer.label, answer.sentences) == ("Not enough evidence", [])
    assert services.times("judge") == 0


def test_an_incomplete_search_says_so():
    _, [papers, _] = ask(one_paper(search=[found(work(1), timed_out=True)]))
    assert papers.incomplete


def test_an_invented_quote_never_reaches_the_page_but_how_many_were_refused_does():
    invented = {
        "papers": [{"n": 1, "stance": "supports", "quote": "Testosterone rose in every one"}],
        "answer": [{"text": "It works.", "papers": [1]}],
    }
    run, events = ask_and_watch(one_paper(judge=[reply(invented)]))
    assert events[-1].label == "Not enough evidence"
    assert not any("Testosterone rose" in event.model_dump_json() for event in events)
    assert "Testosterone rose" in json.dumps([d.text for d in run.dropped])  # but we can see it
    [quote, sentence] = events[-2].out["refused"]
    assert quote == {
        "what": "row",
        "why": "the quote isn't in this paper's abstract",
        "paper": 1,
    }
    assert sentence["why"] == "no checked quote behind it"
