"""The numbers we watch are added up from the records."""

import json
import sys

from evidence_engine.monitor import (
    called_wrong,
    main,
    own_summary,
    percentile,
    read,
    read_own,
    read_reports,
    share,
    summary,
)
from evidence_engine.records import Asked, Dropped, Judgement, Run, Step


def run(seconds=1.0, **other):
    return Run(
        text="x", release="r", model="m", steps=[Step(name="judge", seconds=seconds, cost=0.01)]
    ).model_copy(update=other)


def test_the_slow_requests_show_and_an_average_would_hide_them():
    times = [1.0] * 90 + [20.0] * 10
    assert percentile(times, 50) == 1.0
    assert percentile(times, 95) == 20.0
    assert percentile([], 95) == 0.0


def test_summary():
    quote = Judgement(paper=1, stance="supports", quote="q", quote_found=True)
    lost = Dropped(what="row", text="q", why="the quote isn't in this paper's abstract")
    numbers = summary(
        [
            run(label="Supported", judgements=[quote], dropped=[lost], query_by="model"),
            run(3.0, label="Not enough evidence", query_by="code", left_out={"unreadable": 2}),
            run(9.0, problem="no_answer"),
        ]
    )
    assert numbers["requests"] == 3
    assert numbers["problems"] == {"no_answer": 1}
    assert numbers["seconds"]["judge"] == {"half": 1.0, "95 of 100": 3.0}  # answers only
    assert numbers["cost"]["all"] == 0.03  # failures cost money too
    assert numbers["quotes dropped"] == 0.5
    assert numbers["query written by code"] == 0.5
    assert numbers["papers nobody could read"] == 2


def test_a_share_of_nothing_says_nothing_instead_of_zero():
    """A 0.0 reads like the worst possible score. The live run of 30 December printed
    "sentence follows from its quotes: 0.0", and nobody had judged a single sentence."""
    assert share(1, 2) == 0.5
    assert share(0, 2) == 0.0
    assert share(0, 0) is None
    numbers = summary([run(label="Not enough evidence")])
    assert numbers["quotes dropped"] is None  # no quote passed and none was refused


def test_a_visitor_who_left_is_neither_an_answer_nor_a_problem():
    numbers = summary([run(label="Supported"), run(40.0, left=True)])
    assert (numbers["left before the answer"], numbers["problems"]) == (1, {})
    assert numbers["labels"] == {"Supported": 1}
    assert numbers["seconds"]["all"] == {"half": 1.0, "95 of 100": 1.0}
    assert numbers["cost"]["all"] == 0.02  # but it cost money


def test_an_answer_that_visitors_call_wrong_is_listed_with_its_question():
    said = [("b", "wrong_side"), ("a", "says_more"), ("a", "wrong_side"), ("a", "says_more")]
    lines = [{"run": run(request_id="a", label="Supported").model_dump(mode="json")}]
    lines += [{"report": {"request_id": number, "reason": reason}} for number, reason in said]
    our_log = "\n".join(map(json.dumps, lines))
    cloud = json.dumps([{"jsonPayload": line} for line in lines])
    for text in (our_log, cloud):
        assert called_wrong(read(text), read_reports(text)) == [
            {
                "answer": "a",
                "reasons": {"says_more": 2, "wrong_side": 1},
                "text": "x",
                "label": "Supported",
            },
            # A saved answer, an old one, or a number that somebody has made up.
            {"answer": "b", "reasons": {"wrong_side": 1}, "text": None, "label": None},
        ]


def own(seconds=1.0, **other):
    """A question to somebody's own documents."""
    out = {
        "answer": {"sentences": 3},
        "reorder": {"passages": 8, "by_words": 2, "by_meaning": 7, "best": 0.9},
        "check": {"sentences": 2, "refused": {"the quote isn't in this passage": 1}},
    }
    steps = [Step(name="answer", seconds=seconds, cost=0.001)]
    models = {"embedding_model": "e", "rerank_model": "r"}
    asked = Asked.model_validate({"release": "r", "model": "m", "says": True} | models)
    return asked.model_copy(update={"steps": steps, "out": out} | other)


def test_the_numbers_of_the_questions_to_own_documents():
    silent = {"reorder": {"passages": 8, "by_words": 4, "by_meaning": 8, "best": None}}
    numbers = own_summary(
        [
            own(),
            own(3.0, says=False, out=silent | {"answer": {"sentences": 0}, "check": {}}),
            own(says=False, out={"search": {"passages": 0}}),  # an empty project
            own(9.0, problem="no_answer", says=None, out={}),
        ]
    )
    assert (numbers["requests"], numbers["problems"]) == (4, {"no_answer": 1})
    assert numbers["seconds"]["answer"] == {"half": 1.0, "95 of 100": 3.0}
    assert numbers["cost"]["one request"] == 0.001
    assert numbers["the documents don't say"] == 0.667
    assert numbers["sentences refused"] == 0.333
    assert numbers["refused because"] == {"the quote isn't in this passage": 1}
    assert numbers["passages read, found by words"] == 0.375  # 6 of 16
    assert numbers["passages read, found by meaning"] == 0.938
    assert numbers["without the reranker"] == 0.5


def test_both_kinds_of_questions_are_counted_apart(tmp_path, monkeypatch, capsys):
    log = tmp_path / "log.jsonl"
    lines = [{"run": run().model_dump(mode="json")}, {"asked": own().model_dump(mode="json")}]
    log.write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["monitor", str(log)])
    main()
    printed = json.loads(capsys.readouterr().out)
    assert (printed["requests"], printed["own documents"]["requests"]) == (1, 1)
    assert len(read(log.read_text())) == len(read_own(log.read_text())) == 1


def test_the_weekly_command_prints_the_numbers_and_what_was_called_wrong(
    tmp_path, monkeypatch, capsys
):
    log = tmp_path / "log.jsonl"
    lines = [
        {"run": run(request_id="a").model_dump(mode="json")},
        {"report": {"request_id": "a", "reason": "says_more"}},
    ]
    log.write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["monitor", str(log)])
    main()
    printed = json.loads(capsys.readouterr().out)
    assert printed["requests"] == 1
    assert "own documents" not in printed  # nobody has asked any
    assert [one["answer"] for one in printed["called wrong"]] == ["a"]


def test_the_same_reader_for_our_log_for_the_cloud_and_for_a_saved_run():
    one = run().model_dump(mode="json")
    our_log = "\n".join(json.dumps(line) for line in ({"message": "start"}, {"run": one}))
    cloud = json.dumps([{"jsonPayload": {"run": one}}, {"textPayload": "other"}])
    saved = json.dumps(one, indent=2)
    assert [len(read(text)) for text in (our_log, cloud, saved)] == [1, 1, 1]
