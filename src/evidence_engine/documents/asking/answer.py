"""Step 5, answer: a language model reads the best passages and fills in one form.

It writes sentences, and for each one it copies the words that show it. The headline comes last,
because it sums up the sentences: a model writes from top to bottom. It has no tools, it sees these
passages only, and nothing it writes reaches the page before step 6.
"""

from collections.abc import Sequence

from evidence_engine import prompts
from evidence_engine.documents.store import Passage
from evidence_engine.records import Step
from evidence_engine.services.form import Form, fill_in
from evidence_engine.services.interface import OwnServices


class Written(Form):
    text: str
    passage: int
    quote: str


class AnswerForm(Form):
    sentences: list[Written]
    headline: str


async def write(
    question: str, passages: Sequence[Passage], *, model: str, step: Step, services: OwnServices
) -> AnswerForm:
    data = {
        "question": question,
        "passages": [
            {"n": n, "document": p.name, "section": p.heading, "text": p.text}
            for n, p in enumerate(passages, start=1)
        ],
    }
    return await fill_in(
        AnswerForm,
        instructions=prompts.load("answer"),
        data=data,
        most_tokens=2000,
        model=model,
        step=step,
        services=services,
    )
