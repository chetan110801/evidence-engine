"""What the page gets to hear of a question to somebody's own documents, besides its steps."""

from uuid import UUID

from evidence_engine.documents.store import Passage
from evidence_engine.records import Record


class Spot(Record):
    """Where a passage stands. The page opens the document there."""

    document: UUID
    name: str  # of the document
    place: int
    page: int | None
    heading: str

    @classmethod
    def of(cls, passage: Passage) -> Spot:
        return cls.model_validate(passage.model_dump(include=set(cls.model_fields)))


class Proof(Spot):
    """The words that a sentence rests on, cut out of the document by our code."""

    quote: str
    start: int  # where they begin and end in the text of the passage
    end: int


class Proven(Record):
    """A sentence of the answer. Without a proof there is none."""

    text: str
    proof: Proof


class Spots(Record):
    """The places that fit best, as soon as they're known. The model reads these and nothing
    else."""

    request_id: str
    spots: list[Spot]


class OwnAnswer(Record):
    """The last event: only what passed the check. Without a sentence, the documents don't say."""

    request_id: str
    headline: str | None
    sentences: list[Proven]
    release: str
    model: str
