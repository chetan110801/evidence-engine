"""The search in somebody's own documents, with a real Postgres: by words, by meaning, and in no
other project."""

import asyncio
from uuid import uuid4

import psycopg
import pytest

from evals import laptop
from evidence_engine.documents.store import Store
from tests.fakes import MODEL

# Three passages and their meaning in two numbers: how much it's about money, how much about keys.
RENT = {"heading": "3. Rent", "text": "The tenant pays 900 euros a month.", "about": [1.0, 0.0]}
KEYS = {"heading": "4. Keys", "text": "Whoever loses one buys a new lock.", "about": [0.1, 1.0]}
PETS = {"heading": "5. Pets", "text": "A cat is fine, a crocodile isn't.", "about": [-1.0, -1.0]}


@pytest.fixture
def found(database):
    """Somebody has a project with these passages, one document for each. Then
    `found(question, about)` says which ones the search brings, best first."""

    def go(question, about, *, passages=(RENT, KEYS, PETS), most=30, model=MODEL, change=None):
        async def told():
            async with Store(laptop.APP.format(database), wait=2) as store:
                ada = f"ada-{uuid4()}"
                project = await make(store, ada)
                for n, passage in enumerate(passages):
                    await add(store, ada, project, n, passage)
                if change:
                    change(project)
                return await store.find(ada, project, question, about, model, most)

        return asyncio.run(told())

    return go


async def add(store, who, project, n, passage, model=MODEL):
    """As the queue leaves it behind. Returns the document's number."""
    made, _ = await store.new_document(who, project, f"{n}.txt", "text", 1, uuid4().bytes * 2)
    job = await store.begin_reading(made.id)
    rows = [{"page": 1, "marks": []} | {k: passage[k] for k in ("heading", "text")}]
    await store.finish_reading(job, 1, 0, rows)
    if passage["about"]:
        await store.keep_embeddings(made.id, model, {0: passage["about"]})
    return made.id


async def make(store, who, name="My flat"):
    return (await store.new_project(who, name)).id


def names(passages):
    return [passage.heading for passage in passages]


def test_the_meaning_finds_what_no_word_would(found):
    [first, *_] = found("What does it cost me to live here?", [1.0, 0.1])
    assert (first.heading, first.by_words, first.by_meaning) == ("3. Rent", None, 1)


def test_a_word_finds_what_the_meaning_misses(found):
    """A name, a number, an article of a law: to the numbers for a meaning, one is like another."""
    passages = found("crocodile", [1.0, 0.0])
    assert names(passages)[0] == "5. Pets"  # last by meaning, first by words
    assert (passages[0].by_words, passages[0].by_meaning) == (1, 3)


def test_what_both_find_comes_first(found):
    passages = found("Who pays for lost keys?", [0.2, 1.0])
    # "pays" stands in the first text, "keys" in the heading of the second one.
    assert names(passages) == ["4. Keys", "3. Rent", "5. Pets"]
    assert {(p.by_words is not None, p.by_meaning) for p in passages[:2]} == {(True, 1), (True, 2)}


def test_one_word_of_the_question_is_enough_and_its_ending_doesnt_matter(found):
    [first, *others] = found("Do I have to pay for the elevator?", [0, 0.1], passages=[RENT, PETS])
    assert (first.heading, first.by_words) == ("3. Rent", 1)
    assert others[0].by_words is None


def test_only_the_best_ones_stay(found):
    assert names(found("Who pays for lost keys?", [0.2, 1.0], most=1)) == ["4. Keys"]


def test_of_two_that_are_equal_the_closer_meaning_comes_first(found):
    """Without a rule, the number of its document would decide, and that's drawn by chance."""
    for _ in range(5):
        passages = found("Who pays euros for keys?", [0.2, 1.0], passages=[RENT, KEYS])
        ranks = [(p.heading, p.by_words, p.by_meaning) for p in passages]
        assert ranks == [("4. Keys", 2, 1), ("3. Rent", 1, 2)]


def test_a_passage_brings_what_it_belongs_to(found):
    [first, *_] = found("keys", [0.0, 1.0])
    assert (first.name, first.place, first.page) == ("1.txt", 0, 1)
    assert first.whole == "1.txt\n4. Keys\nWhoever loses one buys a new lock."
    assert first.model_copy(update={"heading": ""}).whole == f"1.txt\n{KEYS['text']}"


def test_numbers_of_another_model_are_never_compared(found):
    """They could be of another length, and then Postgres would refuse the whole question."""
    passages = found("crocodile", [1.0, 0.0, 0.0], model="another/model")
    assert [(p.heading, p.by_words, p.by_meaning) for p in passages] == [("5. Pets", 1, None)]


def test_a_passage_without_numbers_is_found_by_its_words(found):
    new = PETS | {"about": None}
    passages = found("crocodile", [1.0, 0.0], passages=[RENT, new])
    assert {(p.heading, p.by_words, p.by_meaning) for p in passages} == {
        ("3. Rent", None, 1),
        ("5. Pets", 1, None),
    }


@pytest.mark.parametrize(
    "question",
    [
        "the of and",  # words that every text has
        "???",
        "it's \"quoted\" and 'so' on",
        r"a back\slash \' or \\ two",
        "'); drop table passage; --",
        "a & b | !c <-> (d:*",
        "https://example.org/a?b=c&d='e' me@example.org /etc/passwd 3.14 -5e10",
        "💧 and 水 and पानी",
        "%s %(question)s %%",
        "x" * 500,
    ],
)
def test_no_question_breaks_the_search(found, question):
    assert len(found(question, [1.0, 0.0])) == 3  # the meaning still finds all of them


def test_another_script_is_found_by_its_exact_word(found):
    hindi = {"heading": "", "text": "किराया हर महीने की तीसरी तारीख को देना है।", "about": None}
    [first] = found("किराया कब देना है?", [1.0, 0.0], passages=[hindi, PETS | {"about": None}])
    assert first.text == hindi["text"]


def test_nothing_comes_from_another_project_or_another_person(database):
    async def told():
        async with Store(laptop.APP.format(database), wait=2) as store:
            ada, bob = f"ada-{uuid4()}", f"bob-{uuid4()}"
            one, two = [await make(store, ada, name) for name in ("one", "two")]
            his = await make(store, bob)
            for who, project, passage in ((ada, one, RENT), (ada, two, KEYS), (bob, his, PETS)):
                await add(store, who, project, 0, passage)
            question = ("The tenant loses a crocodile", [1.0, 1.0], MODEL, 30)
            return [
                names(await store.find(who, project, *question))
                for who, project in ((ada, one), (ada, two), (bob, his), (bob, one), (ada, his))
            ]

    assert asyncio.run(told()) == [["3. Rent"], ["4. Keys"], ["5. Pets"], [], []]


def test_what_is_deleted_isnt_found_any_more(found, database):
    def change(project):
        with psycopg.connect(laptop.OWNER.format(database)) as db:
            db.execute("delete from document where project = %s and name = '1.txt'", [project])

    assert "4. Keys" not in names(found("keys", [0.0, 1.0], change=change))
