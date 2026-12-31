"""What travels through the seven steps.

Every record stands here once, so the API, the log and the test runs all use the same fields.
A `Run` collects what each step received and returned. It never holds an abstract: only
`ReadPaper` has one, and that lives in memory for as long as the request does.
"""

import re
import time
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, computed_field

type Kind = Literal["claim", "question"]
type Stance = Literal["supports", "contradicts", "answers", "doesnt_say"]
type Label = Literal["Supported", "Contradicted", "Papers disagree", "Not enough evidence"]
type Reason = Literal[
    "empty",
    "too_long",
    "slow_down",
    "search_down",
    "used_up",
    "no_answer",
    "projects_down",
    "broken",
]

type Doubt = Literal[
    "quote_doesnt_fit", "wrong_side", "says_more", "papers_missing", "something_else"
]

_DOI = re.compile(r"https://doi\.org/10\.\d{4,9}/\S+")


class Record(BaseModel):
    """The base of all records: once made, it doesn't change."""

    model_config = ConfigDict(frozen=True)


class Paper(Record):
    id: str
    doi: str | None
    title: str
    year: int | None
    journal: str | None
    type: str
    cited_by: int
    retracted: bool

    @computed_field
    @property
    def link(self) -> str:
        """Built by our code from checked parts. A link that a model wrote is never shown."""
        return self.doi if self.doi and _DOI.fullmatch(self.doi) else self.id


class ReadPaper(Paper):
    """A paper with its abstract: what the model reads and the quotes are compared with."""

    abstract: str = Field(repr=False)

    def without_text(self) -> Paper:
        return Paper.model_validate(self.model_dump(exclude={"abstract", "link"}))


class Judgement(Record):
    paper: int  # its number in this answer, counted from 1
    stance: Stance
    quote: str
    quote_found: bool


class Sentence(Record):
    text: str
    papers: tuple[int, ...]


class Dropped(Record):
    what: Literal["row", "sentence"]
    text: str
    why: str
    paper: int | None = None


class Checked(Record):
    """The result of step 6: only what passed the check, and what didn't, with the reason."""

    label: Label | None  # None: a question that has an answer
    judgements: tuple[Judgement, ...]
    sentences: tuple[Sentence, ...]
    dropped: tuple[Dropped, ...]


class Step(BaseModel):
    """What one step took. The cost and the time of an answer are the sums of these."""

    name: str
    seconds: float = 0.0
    calls: int = 0
    tokens_read: int = 0
    tokens_written: int = 0
    cost: float = 0.0
    problem: str | None = None  # why a call failed. It stays, also when the repeat then worked
    _began: float = PrivateAttr(default_factory=time.perf_counter)

    def so_far(self) -> float:
        """Seconds since it began, with the pause before a repeat."""
        return time.perf_counter() - self._began

    def took(self, usage: dict[str, Any] | None) -> None:
        """One more call to a model, and what it says about its tokens and its price."""
        usage = usage or {}
        self.calls += 1
        self.tokens_read += usage.get("prompt_tokens") or usage.get("total_tokens") or 0
        self.tokens_written += usage.get("completion_tokens") or 0
        self.cost += usage.get("cost") or 0.0

    def done(self, **out: object) -> StepDone:
        return StepDone(**self.model_dump(), out=out)


class StepDone(Step):
    """The event after each step: what it took, and what came out of it. The page draws it live."""

    out: dict[str, Any]


class Measured(BaseModel):
    """What every request leaves behind, whatever it asks: its steps, and what they took."""

    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    time: datetime = Field(default_factory=lambda: datetime.now(UTC))
    release: str
    model: str
    problem: Reason | None = None
    left: bool = False  # the visitor closed the page before the end
    steps: list[Step] = []

    @computed_field
    @property
    def cost(self) -> float:
        return round(sum(step.cost for step in self.steps), 6)

    @computed_field
    @property
    def seconds(self) -> float:
        return round(sum(step.seconds for step in self.steps), 3)

    @contextmanager
    def step(self, name: str) -> Generator[Step]:
        """Measure a step, also when it fails: a failed call costs time and money too.
        The repeat of a step goes on with its line."""
        if not self.steps or self.steps[-1].name != name:
            self.steps.append(Step(name=name))
        step = self.steps[-1]
        try:
            yield step
        finally:
            step.seconds = round(step.so_far(), 3)

    def done(self, step: Step, **out: object) -> StepDone:
        return step.done(**out)


class Run(Measured):
    """One request about papers from start to end: the line in the log, and the file of a test
    run."""

    text: str
    kind: Kind | None = None
    query: str | None = None
    query_by: Literal["model", "code"] | None = None
    found: int | None = None  # how many papers match the query
    incomplete: bool = False  # the search ran out of time and says so
    given: list[Paper] = []  # what the model read, in this order
    retracted: list[Paper] = []  # shown apart, never counted
    left_out: dict[str, int] = {}  # reason: how many
    form: dict[str, int] = {}  # what the model filled in, counted before the check
    judgements: list[Judgement] = []
    sentences: list[Sentence] = []
    dropped: list[Dropped] = []
    label: Label | None = None

    @computed_field
    @property
    def supports(self) -> int:
        return sum(j.stance == "supports" for j in self.judgements)

    @computed_field
    @property
    def contradicts(self) -> int:
        return sum(j.stance == "contradicts" for j in self.judgements)


class Asked(Measured):
    """A question to somebody's own documents, in numbers. The question, the documents and the
    answer belong to their owner. No word of them is in here, so none gets into a log."""

    embedding_model: str
    rerank_model: str
    out: dict[str, dict[str, Any]] = {}  # what came out of each step, as the page hears it
    says: bool | None = None  # do the documents say something about it?

    def done(self, step: Step, **out: object) -> StepDone:
        self.out[step.name] = out
        return super().done(step, **out)


# ---------------------------------------------------------------- what the page sends


class Question(Record):
    text: str = Field(max_length=5000)  # far above our limit, whose message is friendlier


class Report(Record):
    """Somebody says that an answer is wrong. It has no room for a text, so nobody tells us
    anything private by accident. And it's what a stranger says, not a fact: a person reads the
    answer before anything changes."""

    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")  # a saved answer has a name
    reason: Doubt


# ---------------------------------------------------------------- what the page gets


class Numbered(Paper):
    n: int


class Papers(Record):
    """The papers, as soon as the search is done."""

    request_id: str
    kind: Kind
    papers: list[Numbered]
    retracted: list[Paper]
    incomplete: bool


class Answer(Record):
    """The last event: only what passed the check."""

    request_id: str
    kind: Kind
    label: Label | None
    supports: int
    contradicts: int
    judgements: list[Judgement]
    sentences: list[Sentence]
    release: str
    model: str


class Problem(Record):
    """In place of an event that can't come: a reason for which the page has a text."""

    request_id: str
    reason: Reason
    until: datetime | None = None  # when asking makes sense again
