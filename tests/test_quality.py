"""The page Quality shows what was measured, and says so when something wasn't."""

import json

import pytest

from evals import cases, quality

SUPPORTED, CONTRADICTED, NOTHING = "Supported", "Contradicted", "Not enough evidence"


def shown():
    return json.loads(quality.FILE.read_text(encoding="utf-8"))


def test_the_page_shows_what_the_cases_and_the_runs_say_now():
    assert quality.FILE.read_text(encoding="utf-8") == quality.text(), (
        "run: python -m evals.quality"
    )


def test_every_pair_is_counted_once():
    runs = shown()["pairs"]
    assert {run["set"] for run in runs if run["todays"]} == {"exam", "choosing"}
    for run in runs:
        assert run["right"] + run["wrong_side"] + run["says_less"] == run["pairs"]
        low, high = run["between"]
        assert low <= 100 * run["wrong_side"] / run["pairs"] <= high


def test_a_line_says_in_one_short_sentence_what_is_special_about_a_case():
    lines = [(one["text"], one["why"]) for one in shown()["cases"]]
    assert len(set(lines)) == len(lines)  # two cases ask the same
    for _, why in lines:
        assert ". " not in why
        assert 30 < len(why) < 110, why


@pytest.mark.parametrize(
    ("part", "whole", "right"),
    [(15, 100, [9, 24]), (0, 10, [0, 31]), (10, 10, [69, 100]), (1, 3, [1, 91])],
)
def test_how_far_off_a_share_could_be(part, whole, right):
    # The exact interval of SciPy's `binomtest`, rounded.
    assert quality.between(part, whole) == right


def leave_behind(folder, command, *labels):
    """What `python -m evals` leaves in its folder: a score, and a record for each case."""
    folder.mkdir()
    summary = {"command": command, "model": "a/model"}
    (folder / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    for n, (right, got) in enumerate(labels):
        record = {
            "case": f"case-{n}",
            "time": "2027-01-02T10:00:00Z",
            "expected": {"label": right},
            "label": got,
        }
        (folder / f"case-{n}.json").write_text(json.dumps(record), encoding="utf-8")


def test_whole_answers_count_only_when_everything_was_asked_anew(tmp_path, monkeypatch):
    monkeypatch.setattr(cases, "RUNS", tmp_path)
    leave_behind(tmp_path / "0001", "--case a", (SUPPORTED, CONTRADICTED))
    leave_behind(tmp_path / "0002", "--all", (SUPPORTED, CONTRADICTED))
    assert quality.answers(quality.numbered()) is None  # so the page says: not measured yet

    said = [(SUPPORTED, CONTRADICTED), (SUPPORTED, NOTHING), (NOTHING, NOTHING), (None, None)]
    leave_behind(tmp_path / "0003", "--all --live", (SUPPORTED, SUPPORTED))
    leave_behind(tmp_path / "0004", "--all --live --save", *said)  # the newest one counts
    leave_behind(tmp_path / "0005", "--case a --live", (SUPPORTED, CONTRADICTED))
    assert quality.answers(quality.numbered()) == {
        "wrong": 1,  # to say too little misleads nobody, and a question has no label
        "of": 3,
        "between": [1, 91],
        "model": "a/model",
        "day": "2027-01-02",
    }
