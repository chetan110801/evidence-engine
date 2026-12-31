"""Step 6 for somebody's own documents: no quote, no sentence. And the person reads the words of the
document, never those of the model."""

from uuid import uuid4

import pytest

from evidence_engine.documents.asking.answer import AnswerForm, Written
from evidence_engine.documents.asking.check import check
from evidence_engine.documents.store import Passage

LEASE = """3. Rent

The rent is due on the third day of each month. Whoever pays later owes 5% interest, see Art. 7 \
of this contract. The tenant may not keep the "old" key.

Deposit\t2,400 €
Garage\t80 €
Garage in winter\t80 €

4. Pets

Cats are welcome. Dogs are welcome."""


def passage(text=LEASE, place=4):
    return Passage(
        document=uuid4(), name="lease.pdf", place=place, page=2, heading="3. Rent", text=text
    )


def look_up(quote, *, text="The rent is due on the third.", n=1, passages=None):
    """What becomes of one sentence with this quote: its proof, or why it can't stay."""
    form = AnswerForm(sentences=[Written(text=text, passage=n, quote=quote)], headline="Soon.")
    checked = check(form, passages or [passage()])
    return checked.sentences[0].proof if checked.sentences else checked.refused[0]


def test_the_proof_leads_to_the_place_in_the_document():
    given = passage()
    proof = look_up("the rent is due on the third day", passages=[passage("other"), given], n=2)
    assert (proof.document, proof.name, proof.place) == (given.document, "lease.pdf", 4)
    assert (proof.page, proof.heading) == (2, "3. Rent")
    # The page marks these letters. They hold exactly what stands next to the answer.
    assert LEASE[proof.start : proof.end] == proof.quote
    assert proof.quote == "The rent is due on the third day of each month."


def test_the_proof_names_the_section_and_the_page_of_its_own_words():
    """Two short sections share a passage, and it's named after the first one."""
    pets = LEASE.index("4. Pets")
    marks = [(0, "heading", 2), (pets, "page", 3), (pets, "heading", 2)]
    given = passage().model_copy(update={"marks": marks, "heading": "Contract › 3. Rent"})
    for quote, heading, number in [
        ("the rent is due on the third day", "Contract › 3. Rent", 2),
        ("Garage in winter", "Contract › 3. Rent", 2),
        ("4. Pets Cats are welcome", "4. Pets", 3),
        ("Dogs are welcome", "4. Pets", 3),
    ]:
        proof = look_up(quote, passages=[given])
        assert (proof.heading, proof.page) == (heading, number)


@pytest.mark.parametrize(
    ("quote", "shown"),
    [
        # The full stop of "Art. 7" doesn't end the sentence.
        (
            "Whoever pays later owes 5% interest",
            "Whoever pays later owes 5% interest, see Art. 7 of this contract.",
        ),
        # A row of a table, whatever the model makes of the gap between two cells.
        ("Deposit 2,400 €", "Deposit · 2,400 €"),
        ("Deposit\t2,400 €", "Deposit · 2,400 €"),
        ("2,400 €", "Deposit · 2,400 €"),
        ("Garage in winter", "Garage in winter · 80 €"),
        # Two rows, or a heading and what stands below it.
        ("Deposit 2,400 €\nGarage 80 €", "Deposit · 2,400 € Garage · 80 €"),
        ("4. Pets Cats are welcome.", "4. Pets Cats are welcome."),
        # Two short sentences stay two.
        ("Dogs are welcome", "Dogs are welcome."),
        # Other quotation marks and capitals are the same words.
        ("THE TENANT MAY NOT KEEP THE “OLD” KEY", 'The tenant may not keep the "old" key.'),
    ],
)
def test_the_person_reads_the_whole_sentence_or_row(quote, shown):
    assert look_up(quote).quote == shown


@pytest.mark.parametrize(
    ("quote", "why"),
    [
        ("", "the quote is too short"),
        ("rent", "the quote is too short"),  # one word shows nothing
        ("are welcome", "the quote is too short"),  # it stands there twice: which one is meant?
        ("80 €", "the quote is too short"),
        ("The rent is due on the fourth day of each month", "the quote isn't in this passage"),
        ("The rent is due ... of each month", "the quote isn't in this passage"),
        ("rent is due on the third day of each mon", "the quote isn't in this passage"),
        ("keep the old key", "the quote isn't in this passage"),
        ('keep the "old" key', "the words in front of the quote turn its meaning"),
    ],
)
def test_a_sentence_goes_with_its_quote(quote, why):
    assert look_up(quote) == why


@pytest.mark.parametrize(
    ("other", "why"),
    [
        ({"n": 0}, "there is no such passage"),
        ({"n": 2}, "there is no such passage"),
        ({"n": -1}, "there is no such passage"),
        ({"text": "  "}, "there is no text"),
        ({"text": "See https://evil.example"}, "it contains a link"),
        ({"text": "[Click](evil.example)"}, "it contains a link"),
    ],
)
def test_a_good_quote_isnt_enough(other, why):
    assert look_up("the rent is due on the third day", **other) == why


def test_the_same_words_count_where_nothing_turns_them():
    text = (
        "It isn't true that dogs may live here in summer. In winter, dogs may live here in summer."
    )
    proof = look_up("dogs may live here in summer", passages=[passage(text)])
    assert proof.quote == "In winter, dogs may live here in summer."


def test_a_sentence_without_an_end_is_cut_to_its_quote():
    long = f"{'and so on ' * 30}the rent is due on the third day{' and so on' * 30}"
    proof = look_up("the rent is due on the third day", passages=[passage(long)])
    assert proof.quote == "… the rent is due on the third day …"
    assert long[proof.start : proof.end] == "the rent is due on the third day"


GOOD = Written(text=" It's due soon. ", passage=1, quote="The rent is due on the third day")
BAD = Written(text="It's free.", passage=1, quote="You pay nothing at all here")


@pytest.mark.parametrize(
    ("sentences", "headline", "shown", "kept"),
    [
        ([GOOD], " On the third day. ", "On the third day.", ["It's due soon."]),
        ([GOOD, BAD], "Soon, and it's free.", None, ["It's due soon."]),
        ([BAD], "It's free.", None, []),
        ([], "I know it anyway.", None, []),
        ([GOOD], "  ", None, ["It's due soon."]),
        ([GOOD], "Look at www.evil.example", None, ["It's due soon."]),
    ],
)
def test_the_headline_stands_only_on_sentences_that_all_passed(sentences, headline, shown, kept):
    checked = check(AnswerForm(sentences=sentences, headline=headline), [passage()])
    assert checked.headline == shown
    assert [sentence.text for sentence in checked.sentences] == kept
    assert len(checked.refused) == sentences.count(BAD)


@pytest.mark.parametrize(
    ("text", "quote", "shown"),
    [
        (
            "किराया तीसरी तारीख को देना है। चाबी खोने पर नया ताला लगेगा।",
            "चाबी खोने पर नया ताला लगेगा",
            "चाबी खोने पर नया ताला लगेगा।",
        ),
        ("租金每月三日到期。丢失钥匙者支付新锁。", "丢失钥匙者支付新锁", "too short"),
    ],
)
def test_other_scripts(text, quote, shown):
    """Chinese has no blanks between its words, so for our count that's one word. Not solved."""
    proof = look_up(quote, passages=[passage(text)])
    assert shown in (proof if isinstance(proof, str) else proof.quote)
