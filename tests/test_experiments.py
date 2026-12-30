"""A measurement on its way to LangSmith: is it the same measurement there?"""

import argparse
import asyncio
import json
from datetime import datetime
from uuid import UUID

import httpx2
import pytest

from evals import __main__ as evals
from evals import cases, experiments, scifact
from evals.experiments import experiment
from tests.fakes import FakeServices, Provider, one_paper, reply

KEY = "lsv2-secret"
TAKEN = httpx2.Response(200, json={"dataset": {}, "experiment": {}})
MEASURED = sorted(f for f in cases.RUNS.glob("[0-9]*") if (f / "summary.json").exists())

# What the real one takes: its published interface, read on 30 December 2026.
OF_ALL = set(
    "experiment_name experiment_description experiment_start_time experiment_end_time dataset_id "
    "dataset_name dataset_description experiment_metadata summary_experiment_scores results".split()
)
OF_A_ROW = set(
    "row_id inputs expected_outputs actual_outputs evaluation_scores start_time end_time run_name "
    "error run_metadata".split()
)


def fits(body):
    """In the form that LangSmith asks for, and with nothing from this machine in it."""
    assert body.keys() <= OF_ALL
    first, last = body["experiment_start_time"], body["experiment_end_time"]
    for row in body["results"]:
        assert row.keys() <= OF_A_ROW
        assert UUID(row["row_id"])
        assert first <= row["start_time"] <= row["end_time"] <= last
        assert datetime.fromisoformat(row["start_time"]).tzinfo
        # "At most 4 decimal places": a price for one row would be refused, so it isn't a score.
        assert all(score["score"] in (0, 1) for score in row["evaluation_scores"])
    numbers = [row["row_id"] for row in body["results"]]
    assert len(set(numbers)) == len(numbers)
    assert "/home/" not in json.dumps(body)
    assert "site-packages" not in json.dumps(body)


def total(body, key):
    scores = [score for row in body["results"] for score in row["evaluation_scores"]]
    return sum(score["score"] for score in scores if score["key"] == key)


@pytest.mark.parametrize("folder", MEASURED, ids=lambda folder: folder.name)
def test_langsmith_counts_what_we_have_counted(folder):
    body = experiment(folder)
    fits(body)
    ours = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    if "set" not in ours:  # our cases, from the question to the label (since 30 December)
        times = len(body["results"]) // ours["cases"]
        assert len(body["results"]) == ours["requests"] == times * ours["cases"]
        passed = total(body, "passed")
        assert ours["passed every time"] * times <= passed
        assert passed <= (ours["passed every time"] + len(ours["passed sometimes"])) * times
        assert bool(total(body, "a rule broken")) == bool(ours["rules broken (must be 0)"])
        assert body["dataset_name"] == "evidence-engine, whole answers"
        assert body["experiment_metadata"] == ours
        return
    assert len(body["results"]) == ours["pairs"]
    assert total(body, "read correctly") == round(ours["R4 read correctly"] * ours["pairs"])
    assert total(body, "a false side") == ours["after the check, a false side"]
    assert body["experiment_metadata"] == ours


def test_the_same_pair_stands_side_by_side_in_two_experiments():
    of_same_set: dict[str, list[set[str]]] = {}
    for folder in MEASURED:
        body = experiment(folder)
        rows = {row["row_id"] for row in body["results"]}
        of_same_set.setdefault(body["dataset_name"], []).append(rows)
    exam, choosing = (of_same_set[f"evidence-engine, SciFact {s}"] for s in ("exam", "choosing"))
    assert len(exam) >= 2
    assert len(choosing) >= 2
    assert all(rows == exam[0] for rows in exam)
    assert all(rows == choosing[0] for rows in choosing)
    assert not exam[0] & choosing[0]


@pytest.fixture
def smith(tmp_path, monkeypatch):
    """A pretend LangSmith, a key for it, and an empty folder for what is measured."""
    monkeypatch.setattr(cases, "RUNS", tmp_path / "runs")
    monkeypatch.setenv("OPENROUTER_API_KEY", "none")
    monkeypatch.setattr("random.uniform", lambda low, high: 0)
    with Provider(TAKEN) as server:
        monkeypatch.setenv("LANGSMITH_API_KEY", KEY)
        monkeypatch.setenv("LANGSMITH_ENDPOINT", server.url)
        yield server


def measure(monkeypatch, services, *options):
    monkeypatch.setattr(evals, "LiveServices", lambda *_: services)
    return asyncio.run(evals.main(evals.read_options([*options, "--live"])))


def test_a_new_measurement_goes_up_by_itself(smith, monkeypatch, capsys):
    measure(monkeypatch, one_paper(), "--case", "power-posing", "vitamin-c-colds", "--times", "2")
    [sent] = smith.asked
    assert (sent.path, sent.headers["x-api-key"]) == ("/v1/api/v1/datasets/upload-experiment", KEY)
    fits(sent.body)
    names = [row["run_name"] for row in sent.body["results"]]
    assert sorted(names) == ["power-posing"] * 2 + ["vitamin-c-colds"] * 2
    [row, _] = [row for row in sent.body["results"] if row["run_name"] == "power-posing"]
    assert row["expected_outputs"] == {"label": "Papers disagree"}
    assert row["actual_outputs"]["label"] == "Contradicted"
    assert row["actual_outputs"]["answer"] == ["One study found no effect."]
    assert total(sent.body, "passed") == 0
    assert "0001 is in LangSmith" in capsys.readouterr().out


def test_a_replay_is_no_measurement(smith):
    assert asyncio.run(evals.main(evals.read_options(["--case", "power-posing", "--replay"]))) == 0
    assert smith.asked == []


def test_a_crash_says_only_that_it_happened(smith, monkeypatch):
    measure(monkeypatch, one_paper(search=[KeyError("a bug")]), "--case", "power-posing")
    [record] = cases.records(cases.RUNS / "0001")
    assert "/home/" in record["crash"] or "site-packages" in record["crash"]
    [sent] = smith.asked
    fits(sent.body)
    assert sent.body["results"][0]["error"] == "broken"


def test_scifact_goes_up_with_the_time_of_each_pair(smith, tmp_path, monkeypatch):
    sentence = "We saw no sign that tea helps us."
    paper = scifact.ReadPaper(
        id="1", doi=None, title="T", year=None, journal=None, type="article", cited_by=0,
        retracted=False, abstract=sentence,
    )  # fmt: skip
    pair = scifact.Pair("Tea helps", paper, "contradicts", (sentence,))
    for name in ("corpus.jsonl", scifact.EXAM[0]):
        (tmp_path / name).touch()  # so that nothing is downloaded
    monkeypatch.setattr(scifact, "DATA", tmp_path)
    monkeypatch.setattr(scifact, "choose", lambda *_: [pair])
    form = reply({"papers": [{"n": 1, "stance": "contradicts", "quote": sentence}], "answer": []})
    services = FakeServices(judge=[form])
    quick = services.model

    async def slow(step, body):
        await asyncio.sleep(0.05)
        return await quick(step, body)

    services.model = slow
    monkeypatch.setattr(scifact, "LiveServices", lambda *_: services)
    asyncio.run(scifact.main(argparse.Namespace(choose=False, model=None, thinking="low")))
    [sent] = smith.asked
    fits(sent.body)
    assert sent.body["experiment_name"] == "0001 claude-haiku-5.5, thinking"
    [row] = sent.body["results"]
    began, ended = (datetime.fromisoformat(row[name]) for name in ("start_time", "end_time"))
    assert 0.05 <= (ended - began).total_seconds() < 5


@pytest.mark.parametrize(
    ("trouble", "why"),
    [
        (httpx2.Response(422, text="row_id: a uuid, please"), "HTTP 422 row_id: a uuid, please"),
        (httpx2.ConnectError("it hangs up"), "RemoteProtocolError"),
    ],
)
def test_what_doesnt_arrive_is_said_and_spoils_nothing(smith, monkeypatch, capsys, trouble, why):
    smith.answers = (trouble,)
    measure(monkeypatch, one_paper(), "--case", "power-posing")
    told = capsys.readouterr()
    assert f"0001 isn't in LangSmith: {why}" in told.err
    assert KEY not in told.out + told.err
    assert (cases.RUNS / "0001" / "summary.json").exists()

    # Later, by hand.
    assert experiments.main([str(cases.RUNS / "0001")]) == 1
    smith.answers = (TAKEN,)
    assert experiments.main([str(cases.RUNS / "0001")]) == 0


def test_the_command_needs_a_measurement_and_a_key(smith, monkeypatch, capsys):
    assert experiments.main([]) == 2
    assert experiments.main([str(cases.RUNS)]) == 2
    monkeypatch.delenv("LANGSMITH_API_KEY")
    assert experiments.main([str(MEASURED[0])]) == 2
    assert "LANGSMITH_API_KEY isn't set" in capsys.readouterr().err
    assert smith.asked == []
