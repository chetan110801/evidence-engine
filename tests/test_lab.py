"""The lab promises what each broken part does to the others. Here every promise is kept."""

import asyncio
import json
import threading

import pytest
import uvicorn

from evals import cases, lab, laptop
from evidence_engine import pipeline
from evidence_engine.api import create_app
from evidence_engine.records import Run
from evidence_engine.settings import get_settings
from evidence_engine.steps.record import record as write
from tests.fakes import FakeServices, found, reply, work
from tests.test_api import ask, events, talk


def switch(broken, case=None):
    return ("POST", "/v1/lab/switch"), {"json": {"broken": broken, "case": case}}


def ask_with(broken, case="power-posing", live=None):
    """Break a part, ask, and give back the steps by name, the last event and the record."""
    app = lab.create_lab(live, pace=0)
    text = cases.load(case).text if case else "Do cats dream?"
    _, response = talk(app, switch(broken, case), ask(text))
    heard = events(response)
    steps = {data["name"]: data for name, data in heard if name == "step"}
    name, last = heard[-1]
    [record] = talk(app, (("GET", f"/v1/lab/records/{last['request_id']}"), {}))
    assert record.json()["rules_broken"] == []  # whatever breaks, no answer may break a rule
    return steps, name, last, record.json()


@pytest.fixture(autouse=True)
def _quick(monkeypatch):
    monkeypatch.setattr("random.uniform", lambda *_: 0)  # LangGraph's pause
    monkeypatch.setattr(pipeline, "LONGEST_PAUSE", 0)
    monkeypatch.setattr(pipeline, "FOR_JUDGE", 0.5)


def test_the_lab_shows_what_leaves_for_langsmith_and_whether_it_does(monkeypatch):
    _, _, last, record = ask_with("nothing")
    question, *steps = record["trace"]
    assert question["extra"]["metadata"]["request_id"] == last["request_id"]
    assert [line["name"] for line in steps] == [step["name"] for step in record["steps"]]
    assert "testosterone" in record["query"]  # our own record has the words, and the trace doesn't
    assert "testosterone" not in json.dumps(record["trace"]).lower()
    assert record["leaves"] is False

    monkeypatch.setenv("LANGSMITH_API_KEY", "any")
    get_settings.cache_clear()
    run = Run(text="x", release="dev", model="a/model")
    assert lab.traced(run.model_dump(mode="json")) == {"trace": [], "leaves": True}  # turned away


def test_a_record_that_is_on_its_way_is_waited_for():
    """The page asks for it as soon as it has the answer: a moment before it's written."""
    app, run = lab.create_lab(pace=0), Run(text="x", release="dev", model="a/model")
    threading.Timer(0.1, write, [run]).start()
    [response] = talk(app, (("GET", f"/v1/lab/records/{run.request_id}"), {}))
    assert response.json()["text"] == "x"


@pytest.mark.parametrize("case", cases.all_ids())
def test_when_nothing_breaks_every_case_plays_its_own_answers(case):
    """Two cases ask the same question, so the text alone doesn't say whose answers to use."""
    steps, name, _, record = ask_with("nothing", case)
    assert name == "answer"
    assert not any(step["problem"] for step in steps.values())
    assert record["expected"]
    wrong = {row["field"] for row in record["expected"] if row["right"] != row["got"]}
    assert wrong <= record["fails_today"].keys()  # a mistake that we know, and the lab says why


def test_the_lab_shows_which_paper_is_missing_and_that_we_know(monkeypatch):
    known = {"key_paper_read": "A letter is read in its place."}
    fields = {"expected": {"key_paper_read": True}, "key_papers": ("x",), "fails_today": known}
    case = cases.load("power-posing").model_copy(update=fields)
    monkeypatch.setattr(cases, "load", lambda _: case)
    *_, record = ask_with("nothing")
    assert record["expected"] == [{"field": "key_paper_read", "right": True, "got": False}]
    assert record["fails_today"] == known


def test_too_many_questions_are_turned_away_before_anything_costs_money():
    steps, name, problem, record = ask_with("limit")
    assert (name, problem["reason"]) == ("problem", "slow_down")
    assert list(steps) == ["limit"]
    assert record["cost"] == 0


def test_without_the_model_our_code_writes_the_query_and_the_papers_still_come():
    live = FakeServices(search=[found(work(1), work(2))])  # this query has no saved answer
    steps, name, problem, _ = ask_with("model", live=live)
    assert (name, problem["reason"]) == ("problem", "no_answer")
    assert steps["query"]["out"]["by"] == "code"
    assert steps["prepare"]["out"]["kept"] == 2


def test_a_broken_form_is_asked_for_once_more():
    steps, name, _, _ = ask_with("form")
    assert name == "answer"
    assert steps["judge"]["calls"] == 2
    assert steps["judge"]["problem"] == "judge: the form is broken"


def test_a_slow_model_is_stopped():
    steps, name, problem, _ = ask_with("slow")
    assert (name, problem["reason"]) == ("problem", "no_answer")
    assert steps["judge"]["problem"] == "out of time"


def test_a_changed_quote_is_refused_and_only_the_record_says_which():
    steps, _, answer, record = ask_with("quote")
    assert (answer["supports"], answer["contradicts"], answer["label"]) == (0, 4, "Contradicted")
    [refused] = steps["check"]["out"]["refused"]
    assert refused["why"] == "the quote isn't in this paper's abstract"
    assert "certainly" in record["dropped"][0]["text"]
    assert "certainly" not in str(steps)
    # No rule is broken, but the case sees that the answer is another one.
    assert record["expected"] == [
        {"field": "label", "right": "Papers disagree", "got": "Contradicted"}
    ]


def test_without_the_search_the_model_is_not_asked_for_an_answer():
    steps, name, problem, _ = ask_with("search")
    assert (name, problem["reason"]) == ("problem", "search_down")
    assert "judge" not in steps


def test_the_question_of_a_case_never_costs_anything(monkeypatch):
    """Not even when a prompt was changed and the saved answers don't fit it any more."""
    monkeypatch.setattr("evidence_engine.steps.judge.prompts.load", lambda _: "Another prompt")
    live = FakeServices(search=[found(work(1))])
    steps, name, problem, _ = ask_with("nothing", live=live)
    assert (name, problem["reason"]) == ("problem", "no_answer")
    assert steps["judge"]["problem"] == "there is no saved answer to this request"
    assert [step for step, _ in live.asked] == ["search"]  # a search is free


def test_the_judge_of_the_lab_sees_a_broken_rule():
    *_, record = ask_with("nothing")
    empty = [{"id": p["id"], "abstract_inverted_index": {}} for p in record["given"]]
    broken = lab.judged(record, empty, None)["rules_broken"]
    assert len(broken) == len(record["judgements"])
    assert all("a quote that isn't in paper" in rule for rule in broken)


def test_any_other_question_goes_to_the_real_services():
    live = FakeServices(
        query=[reply({"kind": "question", "query": "cats AND dreams"})], search=[found()]
    )
    steps, name, answer, record = ask_with("nothing", case=None, live=live)
    assert (name, answer["label"]) == ("answer", "Not enough evidence")
    assert steps["query"]["out"]["query"] == "cats AND dreams"
    assert record["expected"] == []


def test_the_page_gets_the_parts_and_the_cases_and_can_run_them_all():
    app = lab.create_lab(pace=0)
    opened, no_part, no_case, ran = talk(
        app,
        (("GET", "/v1/lab"), {}),
        switch("doors"),
        switch("nothing", "../../secrets"),
        (("POST", "/v1/lab/cases"), {}),
    )
    assert [part["name"] for part in opened.json()["breaks"]] == list(lab.BREAKS)
    assert [case["id"] for case in opened.json()["cases"]] == cases.all_ids()
    assert (no_part.status_code, no_case.status_code) == (422, 422)
    assert [case["case"] for case in ran.json()["cases"]] == cases.all_ids()
    assert all(case["passed"] or case["known"] for case in ran.json()["cases"])
    assert ran.json()["scores"]["rules broken (must be 0)"] == 0


@pytest.mark.parametrize(
    ("quote", "why"),
    [
        ("Participants felt slightly more in charge", None),
        ("power posing increases testosterone in adults", "turn its meaning"),
        ("power posing certainly increases testosterone", "isn't in this paper's abstract"),
        ("more in charge", "too short"),
    ],
)
def test_the_check_alone(quote, why):
    abstract = (
        "We found no evidence that power posing increases testosterone in adults. "
        "Participants felt slightly more in charge."
    )
    verdict = lab.try_the_check(abstract, quote)
    assert verdict["counts"] is (why is None)
    assert why is None or why in verdict["why"]


def test_only_this_laptop_can_reach_the_lab(monkeypatch, capsys):
    started = []
    monkeypatch.setattr(laptop, "start", lambda: "Docker isn't installed")

    async def serve(server):
        started.append(server.config)

    monkeypatch.setattr(uvicorn.Server, "serve", serve)
    asyncio.run(lab.main())
    [config] = started
    assert config.host == "127.0.0.1"
    # The tests call the lab "http://test", as a website would that points its name here.
    [answer] = talk(config.app, (("GET", "/v1/lab"), {}))
    assert answer.status_code == 400
    # Without Docker there are papers, and it says what is missing.
    assert "no projects this time: Docker isn't installed" in capsys.readouterr().out


def test_without_the_login_there_are_no_mails(monkeypatch):
    monkeypatch.setattr(laptop, "ABOUT", "http://127.0.0.1:9")  # nobody is there
    [answer] = talk(lab.create_lab(pace=0), (("GET", "/v1/lab/mails"), {}))
    assert answer.status_code == 503


def test_the_visitors_api_knows_none_of_this():
    [answer] = talk(create_app(FakeServices()), (("GET", "/v1/lab"), {}))
    assert answer.status_code == 404
