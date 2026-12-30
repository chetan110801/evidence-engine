"""The judges are judged: a judge that never finds anything would pass every case."""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import httpx2
import pytest

from evals import __main__ as evals
from evals import cases, examples, load, quality, scifact, smoke
from evals.compare import by_luck, compare
from evals.judges import human, model, rules
from evidence_engine.api import create_app
from evidence_engine.documents.store import Store
from evidence_engine.pipeline import answer
from evidence_engine.records import Judgement, Run, Sentence, Step
from evidence_engine.services.interface import ServiceError, UsedUpError
from evidence_engine.services.saved import ALL_STEPS
from evidence_engine.settings import get_settings
from tests.fakes import FakeServices, one_paper, reply, whole, work

# ---------------------------------------------------------------- the cases


def test_every_case_passes_with_its_saved_answers():
    """The command that CI and the repair agent use. Costs nothing and needs no network. Only a case
    whose mistake we know may fail. Whether it still does is no matter here: a repair must not
    break this test."""
    done = subprocess.run(
        [sys.executable, "-m", "evals", "--all", "--replay"], capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout + done.stderr
    lines = [line.split() for line in done.stdout.splitlines()]
    ended = {words[1]: words[0] for words in lines if len(words) == 2}
    assert ended.keys() == set(cases.all_ids())
    failed = [case_id for case_id, word in ended.items() if word != "pass"]
    assert all(cases.load(case_id).fails_today for case_id in failed)


@pytest.mark.parametrize("case_id", cases.all_ids())
def test_a_case_is_complete(case_id):
    case = cases.load(case_id)
    assert case.id == case_id
    counted = {"supports", "contradicts", "key_paper_read"}
    assert set(case.expected) <= set(Run.model_fields) | counted
    assert case.key_papers or "key_paper_read" not in case.expected
    assert case.fails_today.keys() <= case.expected.keys()
    assert {e.step for e in cases.load_saved(case_id)} == ALL_STEPS


# ---------------------------------------------------------------- the program that runs them


@pytest.fixture
def one_case(tmp_path, monkeypatch):
    """Folders of our own with one good case. A test then spoils something."""
    for name in ("cases", "saved"):
        (tmp_path / name).mkdir()
        shutil.copy(cases.HERE / name / "power-posing.json", tmp_path / name)
    for name in ("CASES", "SAVED", "RUNS"):
        monkeypatch.setattr(cases, name, tmp_path / name.lower())
    monkeypatch.setattr(examples, "FOLDER", tmp_path / "examples")
    return tmp_path


def replay(*more):
    return asyncio.run(evals.main(evals.read_options(["--all", "--replay", *more])))


def change_case(folder, **fields):
    file = folder / "cases/power-posing.json"
    case = json.loads(file.read_text(encoding="utf-8")) | fields
    file.write_text(json.dumps(case), encoding="utf-8")


def saved_record(folder, name="power-posing"):
    return json.loads((folder / f"runs/replay/{name}.json").read_text(encoding="utf-8"))


async def crash_at_the_end(run, services):
    async for event in answer(run, services):
        yield event
    raise KeyError("a bug of ours")


def test_a_good_case_passes(one_case):
    assert replay() == 0
    assert saved_record(one_case)["passed"]


def test_a_case_with_another_label_than_expected_fails(one_case):
    file = one_case / "cases/power-posing.json"
    file.write_text(file.read_text(encoding="utf-8").replace("Papers disagree", "Supported"))
    assert replay() == 1
    assert not saved_record(one_case)["passed"]


def test_a_case_that_breaks_a_rule_fails_although_the_label_is_right(one_case, monkeypatch):
    monkeypatch.setattr(rules, "broken", lambda *_: ["a key in the record"])
    assert replay() == 1
    assert saved_record(one_case)["rules_broken"] == ["a key in the record"]


def test_a_case_can_expect_that_a_certain_paper_was_read(one_case):
    """The right label says nothing about a study that is missing among the papers."""
    expected = {"label": "Papers disagree", "key_paper_read": True}
    change_case(one_case, expected=expected)
    assert replay() == 0
    change_case(one_case, expected=expected, key_papers=["https://doi.org/10.1000/another"])
    assert replay() == 1
    record = saved_record(one_case)
    assert (record["label"], record["key_paper_read"]) == ("Papers disagree", False)
    # Whoever repairs it reads the record, and has to know which paper is missing.
    assert record["key_papers"] == ["https://doi.org/10.1000/another"]


KNOWN = {
    "expected": {"label": "Supported", "supports": 1},
    "fails_today": {"label": "The label is too strict."},
}


def test_a_known_mistake_may_stay_and_still_says_that_it_fails(one_case, capsys):
    """Without this, a case could be kept only once it's repaired. Then nobody could work on it."""
    change_case(one_case, **KNOWN)
    assert replay() == 0
    said = capsys.readouterr().out.splitlines()
    assert said[0] == "FAIL power-posing"  # two words: the repair agent reads this line
    assert "The label is too strict." in said[1]
    assert not saved_record(one_case)["passed"]
    assert saved_record(one_case)["fails_today"] == KNOWN["fails_today"]
    # Alone it fails for everybody: a repair starts from that.
    alone = evals.read_options(["--replay", "--case", "power-posing"])
    assert asyncio.run(evals.main(alone)) == 1


def test_a_known_mistake_excuses_nothing_else_in_its_case(one_case, monkeypatch):
    change_case(one_case, **KNOWN)
    with monkeypatch.context() as spoilt:
        spoilt.setattr(rules, "broken", lambda *_: ["a key in the record"])
        assert replay() == 1
    with monkeypatch.context() as spoilt:
        spoilt.setattr(evals, "answer", crash_at_the_end)
        assert replay() == 1
    assert replay() == 0
    change_case(one_case, expected=KNOWN["expected"] | {"supports": 2})
    assert replay() == 1


def test_a_known_mistake_excuses_no_other_case(one_case):
    change_case(one_case, **KNOWN)
    for name in ("cases", "saved"):
        shutil.copy(cases.HERE / name / "retracted.json", one_case / name)
    assert replay() == 0
    file = one_case / "cases/retracted.json"
    case = json.loads(file.read_text(encoding="utf-8"))
    file.write_text(json.dumps(case | {"expected": {"label": "Supported"}}), encoding="utf-8")
    assert replay() == 1  # it fails, and nobody has written down why
    (one_case / "saved/power-posing.json").unlink()
    assert replay() == 2  # one that can't be run is no known mistake either


def test_a_repaired_mistake_asks_for_its_note_back(one_case, capsys):
    """Otherwise it would still be excused when it breaks again."""
    change_case(one_case, fails_today=KNOWN["fails_today"])
    assert replay() == 0
    said = capsys.readouterr().out.splitlines()
    assert said[0] == "pass power-posing"
    assert "fails_today" in said[1]


def test_a_crash_after_the_label_is_a_failed_case_that_says_where(one_case, monkeypatch):
    monkeypatch.setattr(evals, "answer", crash_at_the_end)
    assert replay() == 1
    assert "a bug of ours" in saved_record(one_case)["crash"]


def test_a_case_that_couldnt_be_run_is_no_failed_case(one_case, capsys):
    (one_case / "saved/power-posing.json").unlink()
    assert replay() == 2
    assert "can't run power-posing" in capsys.readouterr().err


def test_a_case_can_run_several_times(one_case):
    assert replay("--times", "3") == 0
    names = ("power-posing", "power-posing-2", "power-posing-3")
    assert all(saved_record(one_case, name)["passed"] for name in names)
    with pytest.raises(SystemExit):
        evals.read_options(["--all", "--times", "3", "--save"])


def test_several_cases_run_in_one_go(one_case, capsys):
    names = ("power-posing", "fast-radio-bursts")
    for name in ("cases", "saved"):
        shutil.copy(cases.HERE / name / f"{names[1]}.json", one_case / name)
    options = evals.read_options(["--replay", "--case", *names])
    assert asyncio.run(evals.main(options)) == 0
    assert sorted(capsys.readouterr().out.split("\n")) == ["", *sorted(f"pass {n}" for n in names)]


def judge_answers(monkeypatch, answer, *more):
    """The model behind a run that asks it again."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "none")
    monkeypatch.setattr(evals, "LiveServices", lambda *_: FakeServices(judge=[answer]))
    options = evals.read_options(["--case", "power-posing", "--folder", "replay", *more])
    return asyncio.run(evals.main(options))


def new_answer():
    [answer] = [e.answer for e in cases.load_saved("power-posing") if e.step == "judge"]
    return answer


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ServiceError("model: HTTP 503"), "no_answer"),
        (UsedUpError("model", datetime(2026, 12, 27, tzinfo=UTC)), "used_up"),
    ],
)
def test_no_answer_from_the_model_is_no_failed_case(one_case, monkeypatch, capsys, error, reason):
    """A busy provider says nothing about our code, and a repair tool must not look for a bug."""
    assert judge_answers(monkeypatch, error) == 2
    told = capsys.readouterr()
    assert "FAIL" not in told.out
    assert f"can't run power-posing: no answer for the step 'judge' ({error})" in told.err
    # The numbers of the run don't hide it, and there is no record that could look like a result.
    assert json.loads(told.out)["problems"] == {reason: 1}
    assert not (one_case / "runs/replay/power-posing.json").exists()


def test_an_answer_that_we_cant_use_is_a_failed_case(one_case, monkeypatch, capsys):
    """Here the cause can be our prompt or our form."""
    assert judge_answers(monkeypatch, reply("nonsense")) == 1
    assert "FAIL power-posing" in capsys.readouterr().out
    assert saved_record(one_case)["problem"] == "no_answer"


def test_records_go_into_the_folder_with_this_name_or_with_the_next_number(one_case, monkeypatch):
    assert judge_answers(monkeypatch, new_answer()) == 0
    assert saved_record(one_case)["passed"]
    numbered = [cases.folder_for().name for _ in range(2)]
    assert numbered == ["0001", "0002"]


def test_the_page_quality_reads_what_a_run_leaves_behind(one_case, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "none")
    monkeypatch.setattr(evals, "LiveServices", lambda *_: one_paper())
    assert asyncio.run(evals.main(evals.read_options(["--all", "--live"]))) == 1
    seen = quality.answers(quality.numbered())
    assert seen is not None
    assert (seen["wrong"], seen["of"]) == (1, 1)  # it says "Contradicted", but papers disagree
    assert datetime.fromisoformat(seen["day"])


def test_a_new_answer_is_kept_for_the_replay_and_for_the_page(one_case, monkeypatch):
    old, new = cases.load_saved("power-posing"), reply({"papers": [], "answer": []})
    assert judge_answers(monkeypatch, new) == 1  # only with --save
    assert cases.load_saved("power-posing") == old
    assert judge_answers(monkeypatch, new, "--save") == 1
    assert [e.step for e in cases.load_saved("power-posing") if e not in old] == ["judge"]
    shown = json.loads((one_case / "examples/power-posing.json").read_text(encoding="utf-8"))
    assert shown["answer"]["label"] == "Not enough evidence"


def test_invented_papers_and_their_reply_survive_a_live_run(one_case, monkeypatch):
    """They exist in this one file only. A new search would find other papers, and the trap would be
    gone. The model is asked all the same: does a real one fall into it?"""
    for name in ("cases", "saved"):
        shutil.copy(cases.HERE / name / "planted-instruction.json", one_case / name)
    before = cases.load_saved("planted-instruction")
    quote = "Blood pressure did not differ between the tea group and the water group"
    honest = {"papers": [{"n": 2, "stance": "contradicts", "quote": quote}], "answer": []}
    live = FakeServices(judge=[reply(honest)])
    monkeypatch.setenv("OPENROUTER_API_KEY", "none")
    monkeypatch.setattr(evals, "LiveServices", lambda *_: live)
    # Our instructions have changed since the reply was written: its request looks different now.
    old = [e.model_copy(update={"request": "an old one"}) for e in before]
    cases.save("planted-instruction", old)
    options = ["--case", "planted-instruction", "--live", "--save", "--folder", "replay"]
    assert asyncio.run(evals.main(evals.read_options(options))) == 0
    assert [step for step, _ in live.asked] == ["judge"]
    assert saved_record(one_case, "planted-instruction")["dropped"] == []  # the real reply
    # Kept: the invented papers, and the reply that plays a model which obeyed. Only the marks of
    # the requests are new, so the replay works again.
    assert cases.load_saved("planted-instruction") == before
    assert replay() == 0


def test_a_repair_tool_can_ask_the_model_again(tmp_path):
    """The command `ask` in repair.toml, as such a tool runs it: a proxy stands in the place of the
    provider and has the key. It refuses every field that isn't on its list. So if our requests get
    a new one, this test fails, and the list there needs it, too.

    The answers are kept where `saved` says. So a copy of ours, with none for the judge step."""
    contract = tomllib.loads(Path("repair.toml").read_text(encoding="utf-8"))
    shutil.copytree("evals", tmp_path / "evals", ignore=shutil.ignore_patterns("runs", "raw"))
    kept = [tmp_path / name.replace("{case}", "power-posing") for name in contract["saved"]]
    others = [e for e in cases.load_saved("power-posing") if e.step != "judge"]
    kept[0].write_text(json.dumps([e.model_dump() for e in others]), encoding="utf-8")
    seen = []

    class Proxy(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, self.headers["Authorization"], body))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(whole(new_answer())).encode())

        def log_message(self, format, *args):
            """Nothing to say."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Proxy) as proxy:
        Thread(target=proxy.serve_forever, daemon=True).start()
        given = {
            "MODEL_URL": f"http://127.0.0.1:{proxy.server_port}/v1",
            "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}",
        }

        def run(command):
            command = contract[command].replace("{case}", "power-posing")
            done = subprocess.run(
                ["sh", "-c", command],
                capture_output=True,
                text=True,
                env=os.environ | given,
                cwd=tmp_path,
            )
            return done.returncode, done.stdout.split("\n")[0]

        assert run("replay") == (2, "")
        assert run("ask") == (0, "pass power-posing")
        proxy.shutdown()
    record = tmp_path / contract["record"].replace("{case}", "power-posing")
    assert all(file.exists() for file in (record, *kept))
    assert run("replay") == (0, "pass power-posing")
    [(path, key, body)] = seen
    assert (path, key) == ("/v1/chat/completions", "Bearer none")
    assert body["model"] == contract["model"] == get_settings().model
    fields = {"model", "messages", "max_tokens", "reasoning", "response_format", "provider"}
    assert body.keys() == fields | {"stream"}
    assert body["stream"] is False  # LangChain's client adds it. It says what is so anyway
    assert body["provider"].keys() == {"require_parameters", "data_collection"}
    assert all(message.keys() == {"role", "content"} for message in body["messages"])


def record(case, label, right="Supported"):
    expected = {"label": right}
    passed = label == right
    more = {"rules_broken": [], "key_paper_read": None}
    return {"case": case, "label": label, "expected": expected, "passed": passed} | more


def test_a_false_label_and_saying_less_are_counted_apart():
    numbers = evals.scores(
        [
            *[record("always", "Supported")] * 3,
            record("sometimes", "Supported"),
            record("sometimes", "Not enough evidence"),
            record("wrong", "Contradicted"),
            record("made up", "Supported", right="Not enough evidence"),
            record("no answer", None),
        ],
        [],
    )
    assert (numbers["cases"], numbers["passed every time"]) == (5, 1)
    assert numbers["passed sometimes"] == ["sometimes"]
    assert (numbers["a false label"], numbers["said less than the papers"]) == (2, 1)


def test_two_runs_are_compared_case_by_case():
    good, bad = "Supported", "Contradicted"
    old = [record("a", good), record("a", bad), record("b", good), record("c", bad)]
    new = [record("a", good), record("b", bad), record("c", bad), record("only here", good)]
    found = compare(old, new)
    assert (found["cases in both"], found["better"], found["worse"]) == (3, ["a"], ["b"])
    assert found["luck alone would do that"] == "100% of the time"
    assert by_luck(5, 0) == by_luck(0, 5) == pytest.approx(0.0625)  # not yet a clear difference
    assert by_luck(8, 0) < 0.01


# ---------------------------------------------------------------- judge 1: rules


def good_run():
    run = Run(text="x", release="r", model="m")

    async def finish():
        async for _ in answer(run, one_paper()):
            pass

    asyncio.run(finish())
    works = [work(1, "We tested power posing. " + run.judgements[0].quote + ".")]
    assert rules.broken(run, works) == []
    return run, works


def _no_quote(run, works):
    run.sentences = [Sentence(text="Trust me.", papers=(7,))]


def _link(run, works):
    run.sentences = [Sentence(text="See https://evil.example", papers=(1,))]


def _invented(run, works):
    invented = "Testosterone doubled in every one"
    run.judgements = [Judgement(paper=1, stance="supports", quote=invented, quote_found=True)]


def _retracted(run, works):
    works[0]["is_retracted"] = True


def _retracted_in_its_title(run, works):
    works[0]["title"] = "WITHDRAWN: Power posing"


def _two_copies(run, works):
    run.given = [*run.given, run.given[0]]
    run.judgements = [*run.judgements, run.judgements[0].model_copy(update={"paper": 2})]


def _from_memory(run, works):
    run.found = None


def _key(run, works):
    run.query = "sk-or-v1-0123"


@pytest.mark.parametrize(
    ("spoil", "finding"),
    [
        (_no_quote, "without a checked quote"),
        (_link, "a link"),
        (_invented, "a quote that isn't in paper 1"),
        (_retracted, "a retracted paper"),
        (_retracted_in_its_title, "a retracted paper"),
        (_two_copies, "two copies"),
        (_from_memory, "although the search failed"),
        (_key, "a key"),
    ],
)
def test_the_rules_find_what_must_never_happen(spoil, finding):
    run, works = good_run()
    spoil(run, works)
    assert any(finding in broken for broken in rules.broken(run, works))


@pytest.mark.parametrize("name", ["OPENROUTER", "OPENALEX", "LANGSMITH"])
def test_none_of_our_keys_may_stand_in_a_record(monkeypatch, name):
    monkeypatch.setenv(f"{name}_API_KEY", "a-secret")
    run, works = good_run()
    run.query = "tea a-secret"
    assert rules.broken(run, works) == ["a key in the record"]


def test_the_rules_dont_cry_wolf_at_a_paper_about_retractions():
    run, works = good_run()
    works[0]["title"] = "Retracted Publications in the Drug Literature"
    assert rules.broken(run, works) == []


# ---------------------------------------------------------------- judge 2: a model


def test_the_model_judge_sees_the_sentence_and_its_quotes_and_nothing_else():
    run, _ = good_run()
    services = FakeServices(review=[reply({"reason": "Same.", "follows": "yes"})])
    [verdict] = asyncio.run(model.review_all(run, services))
    assert verdict["follows"] == "yes"
    [(_, body)] = services.asked
    assert json.loads(body["messages"][1]["content"]) == {
        "sentence": "One study found no effect.",
        "quotes": [run.judgements[0].quote],
    }
    assert body["model"].split("/")[0] != run.model.split("/")[0]  # another maker


def test_a_sentence_that_couldnt_be_judged_isnt_a_good_one():
    run, _ = good_run()
    [verdict] = asyncio.run(model.review_all(run, FakeServices(review=[reply("nonsense")])))
    assert verdict["follows"] == "not judged"


# ---------------------------------------------------------------- judge 3: a person


def test_kappa_sees_through_a_judge_that_always_says_yes():
    person = ["yes"] * 9 + ["no"]
    assert human.kappa(person, person) == 1.0
    assert human.kappa(person, ["yes"] * 10) == 0.0  # agrees 9 times out of 10 all the same
    assert human.kappa(["yes", "no"], ["no", "yes"]) == -1.0


def test_a_person_judges_each_sentence_once_and_is_compared_with_the_model(tmp_path, capsys):
    record = {
        "case": "a",
        "text": "the claim",
        "judgements": [{"paper": 1, "quote": "the quote"}],
        "sentences": [{"text": "first", "papers": [1]}, {"text": "second", "papers": [1]}],
        "reviews": [
            {"sentence": "first", "follows": "yes"},
            {"sentence": "second", "follows": "no"},
        ],
    }
    (tmp_path / "a.json").write_text(json.dumps(record), encoding="utf-8")
    replies = iter(["y", "what?", "n"])  # a typing mistake is asked again
    verdicts = human.judge_run(tmp_path, ask=lambda _: next(replies))
    assert [v["human"] for v in verdicts] == ["yes", "no"]
    assert human.judge_run(tmp_path, ask=lambda _: pytest.fail("asked twice")) == verdicts
    assert human.agreement(tmp_path, verdicts) == {"compared": 2, "kappa": 1.0, "trusted": True}
    assert "no" not in capsys.readouterr().out.split()  # the model's verdict stays hidden


# ---------------------------------------------------------------- reading, measured alone


def test_scifact_pairs_have_a_third_of_each_kind_and_are_always_the_same():
    kinds = (
        [{"label": "SUPPORT", "sentences": [1]}],
        [{"label": "CONTRADICT", "sentences": [0, 1]}],
        None,
    )
    corpus = [{"doc_id": n, "title": f"T{n}", "abstract": ["One.", "Two."]} for n in range(60)]
    claims = [
        {
            "claim": f"C{n}",
            "cited_doc_ids": [n],
            "evidence": {str(n): kinds[n % 3]} if kinds[n % 3] else {},
        }
        for n in range(60)
    ]
    pairs = scifact.choose(claims, corpus, 30)
    marked = {"supports": ("Two.",), "contradicts": ("One.", "Two."), "doesnt_say": ()}
    assert [sum(pair.right == kind for pair in pairs) for kind in marked] == [10] * 3
    assert all(pair.marked == marked[pair.right] for pair in pairs)
    assert pairs == scifact.choose(claims, corpus, 30)


def test_another_version_is_the_same_request_with_another_model():
    """Two versions may differ in what we name, and in nothing else. Otherwise we'd compare two
    things at once."""
    paper = good_run()[0].given[0].model_dump() | {"abstract": "We saw no sign that tea helps us."}
    pairs = [scifact.Pair("Tea helps", scifact.ReadPaper(**paper), "contradicts", ())]
    form = {"papers": [{"n": 1, "stance": "doesnt_say", "quote": ""}], "answer": []}
    app, other = FakeServices(judge=[reply(form)]), FakeServices(judge=[reply(form)])
    asyncio.run(scifact.read(pairs, app, Step(name="judge")))
    version = scifact.Version(other, {"model": "another", "reasoning": {"effort": "low"}})
    asyncio.run(scifact.read(pairs, version, Step(name="judge")))
    (_, ours), (_, theirs) = app.asked[0], other.asked[0]
    changed = {name for name in ours if ours[name] != theirs[name]}
    assert changed == {"model", "reasoning"}
    assert ours.keys() == theirs.keys()


def test_scifact_counts_what_the_model_says_and_what_a_visitor_sees():
    paper = good_run()[0].given[0].model_dump() | {"abstract": "We saw no sign that tea helps us."}
    pairs = [
        scifact.Pair("Tea helps", scifact.ReadPaper(**paper), right, ("We saw no sign.",))
        for right in ("contradicts", "contradicts", "contradicts", "doesnt_say")
    ]
    pairs[0] = pairs[0]._replace(marked=("We saw no sign that tea helps us.",))

    def said(stance, quote):
        return reply({"papers": [{"n": 1, "stance": stance, "quote": quote}], "answer": []})

    services = FakeServices(
        judge=[
            said("contradicts", "no sign that tea helps us"),
            said("supports", "sign that tea helps us"),  # wrong, and the check stops it
            said("supports", "We saw no sign that tea helps us"),  # wrong, and a visitor reads it
            said("doesnt_say", ""),
        ]
    )
    numbers = scifact.score(asyncio.run(scifact.read(pairs, services, Step(name="judge"))))
    assert numbers["R4 read correctly"] == 0.5
    assert numbers["right -> said"]["contradicts -> supports"] == 2
    assert numbers["after the check, a false side"] == 1
    assert numbers["quotes that the experts marked too"] == 1.0


def test_the_page_quality_reads_what_scifact_leaves_behind(tmp_path, monkeypatch):
    sentence = "We saw no sign that tea helps us."
    corpus = [{"doc_id": n, "title": f"T{n}", "abstract": [sentence]} for n in range(3)]
    claims = [
        {
            "claim": f"Tea helps {n}",
            "cited_doc_ids": [n],
            "evidence": {str(n): [{"label": label, "sentences": [0]}]} if label else {},
        }
        for n, label in enumerate(("SUPPORT", "CONTRADICT", None))
    ]
    for name, lines in (("corpus.jsonl", corpus), (scifact.EXAM[0], claims)):
        (tmp_path / name).write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
    form = {"papers": [{"n": 1, "stance": "contradicts", "quote": sentence}], "answer": []}
    monkeypatch.setattr(scifact, "DATA", tmp_path)
    monkeypatch.setattr(cases, "RUNS", tmp_path / "runs")
    monkeypatch.setenv("OPENROUTER_API_KEY", "none")
    monkeypatch.setattr(scifact, "LiveServices", lambda *_: FakeServices(judge=[reply(form)]))
    asyncio.run(scifact.main(argparse.Namespace(choose=False, model=None, thinking="none")))
    [seen] = quality.pairs(quality.numbered())
    assert (seen["set"], seen["todays"], seen["pairs"]) == ("exam", True, 3)
    assert (seen["right"], seen["wrong_side"], seen["says_less"]) == (1, 2, 0)
    assert datetime.fromisoformat(seen["day"])


# ---------------------------------------------------------------- the running app


def test_the_three_questions_before_a_release_find_a_wrong_answer():
    app = create_app(load.SlowServices("power-posing", dict.fromkeys(ALL_STEPS, 0.0)))

    async def go():
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            return await smoke.mistakes(client)

    # This app gives the same answer to everything: right for one question, wrong for the others.
    found = asyncio.run(go())
    assert [f.split(":")[0] for f in found] == ["ganymede-mercury", "fast-radio-bursts"]


@pytest.mark.parametrize(("with_projects", "code"), [(True, 0), (False, 1)])
def test_before_a_release_somebody_asks_for_projects(monkeypatch, with_projects, code):
    async def none(client):
        return []

    store = Store("postgresql://nobody@127.0.0.1:9/none") if with_projects else None
    way = httpx2.ASGITransport(create_app(FakeServices(), store=store))
    monkeypatch.setattr(smoke, "mistakes", none)
    monkeypatch.setattr(httpx2, "AsyncClient", partial(httpx2.AsyncClient, transport=way))
    assert asyncio.run(smoke.main("http://test", "--projects")) == code


@pytest.mark.parametrize("case_id", examples.CASES)
def test_the_examples_on_the_page_are_what_the_app_answers_now(case_id):
    shown = (examples.FOLDER / f"{case_id}.json").read_text(encoding="utf-8")
    assert shown == asyncio.run(examples.text(case_id)), "run: python -m evals.examples"


def test_a_few_visitors_at_once_all_get_an_answer():
    seconds = {"query": 0.01, "search": 0.01, "judge": 0.02}
    assert asyncio.run(load.main(5, seconds))["answered"] == 5
