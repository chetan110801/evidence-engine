"""The numbers we watch are added up from the records."""

import json

from evidence_engine.monitor import percentile, read, summary
from evidence_engine.records import Dropped, Judgement, Run, Step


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
            run(3.0, label="Not enough evidence", query_by="code"),
            run(9.0, problem="no_answer"),
        ]
    )
    assert numbers["requests"] == 3
    assert numbers["problems"] == {"no_answer": 1}
    assert numbers["seconds"]["judge"] == {"half": 1.0, "95 of 100": 3.0}  # answers only
    assert numbers["cost"]["all"] == 0.03  # failures cost money too
    assert numbers["quotes dropped"] == 0.5
    assert numbers["query written by code"] == 0.5


def test_a_visitor_who_left_is_neither_an_answer_nor_a_problem():
    numbers = summary([run(label="Supported"), run(40.0, left=True)])
    assert (numbers["left before the answer"], numbers["problems"]) == (1, {})
    assert numbers["labels"] == {"Supported": 1}
    assert numbers["seconds"]["all"] == {"half": 1.0, "95 of 100": 1.0}
    assert numbers["cost"]["all"] == 0.02  # but it cost money


def test_the_same_reader_for_our_log_for_the_cloud_and_for_a_saved_run():
    one = run().model_dump(mode="json")
    our_log = "\n".join(json.dumps(line) for line in ({"message": "start"}, {"run": one}))
    cloud = json.dumps([{"jsonPayload": {"run": one}}, {"textPayload": "other"}])
    saved = json.dumps(one, indent=2)
    assert [len(read(text)) for text in (our_log, cloud, saved)] == [1, 1, 1]
