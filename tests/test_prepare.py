"""Step 4: which papers are read, and which never count."""

import pytest

from evidence_engine.steps.prepare import prepare, rebuild
from tests.fakes import work


def test_the_abstract_is_put_back_together():
    assert rebuild({"the": [0, 2], "moon": [1], "sun": [3]}) == "the moon the sun"
    assert rebuild(None) == ""


def test_at_most_twelve_papers_in_the_order_of_the_search():
    ready = prepare([work(n) for n in range(1, 16)])
    assert [p.title for p in ready.papers] == [f"Paper {n}" for n in range(1, 13)]
    assert ready.left_out == {"not among the first 12": 3}


def test_only_kinds_we_know_and_texts_of_a_sensible_length():
    short = work(2, abstract_inverted_index={"Too": [0], "short": [1]})
    whole_text = work(5, "word " * 1000)
    ready = prepare([work(1, type="dataset"), short, work(3, title=None), work(4), whole_text])
    assert [p.title for p in ready.papers] == ["Paper 4"]
    assert ready.left_out == {"not a paper": 2, "abstract too short or too long": 2}


ODD = {
    "nothing": None,
    "a text": "a text",
    "no number": work(9, id=None),
    "a title in a list": work(9, title=["Tea"]),
    "a kind in a list": work(9, type=["article"]),
    "a year in words": work(9, publication_year="unknown"),
    "a journal without its name": work(9, primary_location="Journal of Tests"),
    "a word without its places": work(9, abstract_inverted_index={"word": None}),
    "half an emoji in the title": work(9, title="half \ud83d"),
    "half an emoji in the abstract": work(9, "half \ud83d"),
}


@pytest.mark.parametrize("odd", ODD.values(), ids=ODD)
def test_one_odd_paper_is_left_out_and_the_others_stay(odd):
    ready = prepare([work(1), odd, work(2)])
    assert [p.title for p in ready.papers] == ["Paper 1", "Paper 2"]
    assert ready.left_out == {"unreadable": 1}


def test_if_most_cant_be_read_their_form_has_changed_and_we_say_nothing():
    """An answer would rest on the few papers that chance has left."""
    with pytest.raises(ValueError, match="most of the papers"):
        prepare([work(1, id=None), work(2, id=None), work(3)])
    assert prepare([]).papers == ()


def test_a_text_without_spaces_is_limited_too():
    # 40 "words", 12,000 characters. The model is paid by length, whatever the language.
    chinese = work(1, " ".join(["\u5b57" * 300] * 40))
    ready = prepare([chinese, work(2)])
    assert [p.title for p in ready.papers] == ["Paper 2"]
    assert ready.left_out == {"abstract too short or too long": 1}


def test_a_title_has_an_end():
    assert len(prepare([work(1, title="a" * 5000)]).papers[0].title) == 1000


def test_copies_count_once_and_the_newest_stays():
    old = work(1, title="Sleep and Memory", publication_year=2018)
    new = work(2, title="Sleep and memory.", publication_year=2021)
    ready = prepare([old, new])
    assert [p.id for p in ready.papers] == ["https://openalex.org/W2"]
    assert ready.left_out == {"copy": 1}


def test_a_newer_copy_without_a_readable_abstract_doesnt_push_out_a_good_one():
    good = work(1, title="Sleep and memory", publication_year=2018)
    fragment = work(2, title="Sleep and memory", publication_year=2021, abstract_inverted_index={})
    assert [p.year for p in prepare([good, fragment]).papers] == [2018]


@pytest.mark.parametrize(
    ("title", "retracted"),
    [
        ("RETRACTED: Tea and sleep", True),
        ("RETRACTED ARTICLE Tea and sleep", True),
        ("[Retracted] Tea and sleep", True),
        ("Withdrawn - Tea and sleep", True),
        ("WITHDRAWN", True),
        # Papers about retractions. OpenAlex has thousands of titles with these words.
        ("Retracted Publications in the Drug Literature", False),
        ("WITHDRAWN—a resource for withdrawn and discontinued drugs", False),
        ("Withdrawn Security Offerings", False),
    ],
)
def test_the_mark_of_a_publisher_isnt_a_title_about_retractions(title, retracted):
    ready = prepare([work(1, title=title)])
    assert (len(ready.retracted), len(ready.papers)) == (int(retracted), int(not retracted))


def test_one_mark_is_enough_to_take_out_every_copy_of_a_retracted_paper():
    marked = work(1, title="Sleep and memory", is_retracted=True)
    copy_without_a_mark = work(2, title="Sleep and memory")
    only_the_word = work(3, title="RETRACTED ARTICLE: Coffee and memory")
    ready = prepare([copy_without_a_mark, marked, only_the_word, work(4)])
    assert [p.title for p in ready.papers] == ["Paper 4"]
    assert len(ready.retracted) == 2
    assert all(p.retracted for p in ready.retracted)


def test_a_title_is_cleaned_and_a_link_is_built_from_checked_parts():
    odd = work(1, title="Water on <i>Mars</i> &amp;  Moon", doi="https://evil.example/10.1/x")
    paper = prepare([odd]).papers[0]
    assert paper.title == "Water on Mars & Moon"
    assert paper.link == "https://openalex.org/W1"  # not the address that came with the paper
