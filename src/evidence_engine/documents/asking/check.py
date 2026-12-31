"""Step 6, check: the rules that no document can talk its way around. Plain code.

1. No checked quote, no sentence.
2. The headline sums up all sentences. If one of them goes, the headline goes, too: it may rest on
   that one.

How a quote is looked up stands in steps/check.py. The person gets the whole sentence around it, or
the whole row of a table, cut out of the document by this code.

It proves that the words stand there. It can't prove that they support the sentence next to them:
that needs a reader, and the person who asked is the first one.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from evidence_engine.documents.asking.answer import AnswerForm, Written
from evidence_engine.documents.asking.records import Proof, Proven, Spot
from evidence_engine.documents.reading.cut import where
from evidence_engine.documents.store import Passage
from evidence_engine.steps.check import FEWEST_WORDS, LINK, Place, find, words

LEAST_WORDS = 2  # for words that stand in their passage only once, such as "Deposit: 2,400 €"


@dataclass(frozen=True)
class Checked:
    headline: str | None
    sentences: list[Proven]
    refused: list[str]  # for each sentence that went: why


def check(form: AnswerForm, passages: Sequence[Passage]) -> Checked:
    kept: list[Proven] = []
    refused: list[str] = []
    for written in form.sentences:
        found = _look_up(written, passages)
        if isinstance(found, str):
            refused.append(found)
            continue
        passage = passages[written.passage - 1]
        heading, page = where(
            passage.heading, passage.page, passage.text, passage.marks, found.start
        )
        here = passage.model_copy(update={"heading": heading, "page": page})
        proof = Proof(
            **dict(Spot.of(here)),
            quote=found.shown(passage.text, between_cells=" · "),
            start=found.start,
            end=found.end,
        )
        kept.append(Proven(text=written.text.strip(), proof=proof))
    headline = form.headline.strip()
    if refused or not kept or LINK.search(headline):
        headline = ""
    return Checked(headline or None, kept, refused)


def _look_up(written: Written, passages: Sequence[Passage]) -> Place | str:
    """Where the quote stands, or why the sentence can't stay."""
    if not written.text.strip():
        return "there is no text"
    if LINK.search(written.text):
        return "it contains a link"
    if not 1 <= written.passage <= len(passages):
        return "there is no such passage"
    if words(written.quote) < LEAST_WORDS:
        return "the quote is too short"
    places = list(find(written.quote, passages[written.passage - 1].text))
    if not places:
        return "the quote isn't in this passage"
    if len(places) > 1 and words(written.quote) < FEWEST_WORDS:
        return "the quote is too short"
    good = [place for place in places if not place.turned]
    return good[0] if good else "the words in front of the quote turn its meaning"
