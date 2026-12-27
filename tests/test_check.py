"""Step 6: the rules that no text can talk its way around."""

import pytest

from evidence_engine.steps.check import check, find
from evidence_engine.steps.judge import ClaimRow, QuestionRow
from evidence_engine.steps.prepare import prepare
from tests.fakes import work

YES = "Sleep improved the memory of all participants"
NO = "Sleep had no effect on memory in this study"
PAPERS = prepare([work(1, YES), work(2, NO), work(3, YES)]).papers


def claim(*rows, sentences=()):
    return check("claim", PAPERS, [ClaimRow(n=n, stance=s, quote=q) for n, s, q in rows], sentences)


@pytest.mark.parametrize(
    ("rows", "label"),
    [
        ([], "Not enough evidence"),
        ([(1, "doesnt_say", "")], "Not enough evidence"),
        ([(1, "supports", YES)], "Supported"),
        ([(2, "contradicts", NO)], "Contradicted"),
        ([(1, "supports", YES), (2, "contradicts", NO), (3, "supports", YES)], "Papers disagree"),
        # The quote of the only paper that supports the claim is invented: it doesn't count.
        (
            [(1, "supports", "Sleep doubles your IQ in a week"), (2, "contradicts", NO)],
            "Contradicted",
        ),
    ],
)
def test_the_label_is_computed_from_checked_quotes(rows, label):
    assert claim(*rows).label == label


@pytest.mark.parametrize(
    ("row", "why"),
    [
        ((9, "supports", YES), "there is no such paper"),
        ((0, "supports", YES), "there is no such paper"),
        ((1, "supports", ""), "the quote is too short"),
        ((1, "supports", "Sleep improved the memory"), "the quote is too short"),
        ((1, "supports", NO), "the quote isn't in this paper's abstract"),
        ((1, "supports", YES.replace("all", "...")), "the quote isn't in this paper's abstract"),
    ],
)
def test_a_row_without_a_checked_quote_is_dropped_with_a_reason(row, why):
    result = claim(row)
    assert result.judgements == ()
    assert [d.why for d in result.dropped] == [why]


QUOTE = "sleep improved the memory of adults"


def shown(abstract, quote=QUOTE):
    """What a visitor reads for this quote, or why it doesn't count."""
    papers = prepare([work(1, abstract)]).papers
    result = check("claim", papers, [ClaimRow(n=1, stance="supports", quote=quote)], [])
    return result.judgements[0].quote if result.judgements else result.dropped[0].why


@pytest.mark.parametrize(
    ("abstract", "sentence"),
    [
        (
            "We asked 90. In all tests, Sleep improved the  memory of adults (p = 0.01). End.",
            "In all tests, Sleep improved the memory of adults (p = 0.01).",
        ),
        # These full stops don't end a sentence.
        *[
            (f"First. {start} {QUOTE}. End.", f"{start} {QUOTE}.")
            for start in ("With or without S. Typhi,", "As in Li et al. (2010),", "At 4% vs. 2%,")
        ],
        (f"{'and so on ' * 30}{QUOTE}", f"… {QUOTE} …"),  # a text without any full stop
    ],
)
def test_the_visitor_reads_the_whole_sentence_as_the_paper_wrote_it(abstract, sentence):
    assert shown(abstract) == sentence


def test_five_words_are_enough_for_a_quote():
    assert shown(f"{QUOTE}.", "improved the memory of adults") == f"{QUOTE}."


@pytest.mark.parametrize(
    "start",
    [
        "We found no evidence that",
        "After a week, we could not show that",  # the comma belongs to something else
        "It is unlikely that",
        "We don’t think that",
        "The study failed to show that",
        "We tested whether",
        "We hypothesized that",
    ],
)
def test_a_quote_that_leaves_out_its_denial_doesnt_count(start):
    assert shown(f"{start} {QUOTE}.") == "the words in front of the quote turn its meaning"


@pytest.mark.parametrize(
    "start",
    ["Mood did not change, but", "Naps had no effect whereas", "As hypothesized,", "Not only did"],
)
def test_a_denial_of_something_else_doesnt_matter(start):
    assert shown(f"{start} {QUOTE}.") == f"{start} {QUOTE}."


def test_the_same_words_count_where_they_are_the_result():
    assert shown(f"We tested whether {QUOTE}. We saw that {QUOTE}.") == f"We saw that {QUOTE}."


def test_a_paper_counts_once_and_never_with_two_stances():
    twice = claim((1, "supports", YES), (1, "supports", YES))
    assert len(twice.judgements) == 1
    both = claim((1, "supports", YES), (1, "contradicts", YES))
    assert both.label == "Not enough evidence"


def test_a_sentence_needs_a_checked_quote_and_must_not_bring_a_link():
    result = claim(
        (1, "supports", YES),
        sentences=[
            ("Sleep helps memory.", [1, 2, 1]),  # paper 2 has no quote: only 1 stays
            ("Sleep helps with everything.", [2]),
            ("Read more at https://evil.example", [1]),
            ("[Click](evil.example)", [1]),
            ("  ", [1]),
        ],
    )
    assert [(s.text, s.papers) for s in result.sentences] == [("Sleep helps memory.", (1,))]
    assert len(result.dropped) == 4


def test_a_question_has_an_answer_or_not_enough_evidence_but_no_verdict():
    rows = [QuestionRow(n=1, stance="answers", quote=YES)]
    assert check("question", PAPERS, rows, [("Sleep helps memory.", [1])]).label is None
    assert check("question", PAPERS, rows, []).label == "Not enough evidence"


@pytest.mark.parametrize(
    ("quote", "text", "stands"),
    [
        ("we were able to repeat it", "We were  able to\nrepeat it.", True),
        ("the “big” effect isn’t there", 'The "big" effect isn\'t there', True),
        ("able to repeat the old result", "we were unable to repeat the old result", False),
        ("significant effect on memory was", "a non-significant effect on memory was", False),
        ("no effect on the memo", "no effect on the memory", False),
    ],
)
def test_word_for_word(quote, text, stands):
    assert bool(list(find(quote, text))) is stands
