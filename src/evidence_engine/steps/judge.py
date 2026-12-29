"""Step 5, judge: one model call reads all the abstracts and fills in one form.

The model says what each paper found and copies the sentence that shows it. It doesn't choose the
label, it can't look anything up, and nothing it writes reaches the visitor before step 6.
"""

from collections.abc import Sequence
from typing import Literal

from evidence_engine import prompts
from evidence_engine.records import Kind, ReadPaper, Step
from evidence_engine.services.form import Form, fill_in
from evidence_engine.services.interface import Services


class ClaimRow(Form):
    n: int
    stance: Literal["supports", "contradicts", "doesnt_say"]
    quote: str


class QuestionRow(Form):
    n: int
    stance: Literal["answers", "doesnt_say"]
    quote: str


class AnswerRow(Form):
    text: str
    papers: list[int]


class ClaimForm(Form):
    papers: list[ClaimRow]
    answer: list[AnswerRow]


class QuestionForm(Form):
    papers: list[QuestionRow]
    answer: list[AnswerRow]


async def judge(
    text: str,
    kind: Kind,
    papers: Sequence[ReadPaper],
    model: str,
    step: Step,
    services: Services,
) -> ClaimForm | QuestionForm:
    data = {
        kind: text,
        "papers": [
            {"n": n, "title": p.title, "year": p.year, "abstract": p.abstract}
            for n, p in enumerate(papers, start=1)
        ],
    }
    return await fill_in(
        ClaimForm if kind == "claim" else QuestionForm,
        instructions=prompts.load("judge"),
        data=data,
        most_tokens=4000,
        model=model,
        step=step,
        services=services,
    )
