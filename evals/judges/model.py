"""A language model as a judge: does this sentence follow from the quotes behind it?

Code can prove that a quote stands in the paper, but not that the sentence says the same as the
quote. A person can, but not for every answer. How we keep this judge honest:
- one narrow question at a time, with three possible answers, not a mark from 1 to 10;
- it sees the sentence and the quotes, not our label, our prompt or who wrote it;
- it writes its reason before its verdict;
- it comes from another maker than the model that wrote the sentence: models tend to like their
  own style;
- it doesn't count until it agrees with a person often enough (judges/human.py);
- it works in the evals only. In a request it would add seconds, cost and one more thing that
  can fail.
"""

from pathlib import Path
from typing import Any, Literal

from evidence_engine.records import Run, Step
from evidence_engine.services.form import Form, fill_in
from evidence_engine.services.interface import ServiceError, Services
from evidence_engine.settings import get_settings

INSTRUCTIONS = Path(__file__).with_name("sentence.md")


class Verdict(Form):
    reason: str
    follows: Literal["yes", "partly", "no"]


async def review(sentence: str, quotes: list[str], services: Services, step: Step) -> Verdict:
    return await fill_in(
        Verdict,
        instructions=INSTRUCTIONS.read_text(encoding="utf-8"),
        data={"sentence": sentence, "quotes": quotes},
        most_tokens=500,
        model=get_settings().review_model,
        step=step,
        services=services,
    )


async def review_all(run: Run, services: Services) -> list[dict[str, Any]]:
    """One verdict for each sentence of the answer. A sentence it couldn't judge says so."""
    quotes = {j.paper: j.quote for j in run.judgements}
    step, verdicts = Step(name="review"), []
    for sentence in run.sentences:
        behind = [quotes[n] for n in sentence.papers]
        try:
            verdict = (await review(sentence.text, behind, services, step)).model_dump()
        except ServiceError as error:
            verdict = {"reason": str(error), "follows": "not judged"}
        verdicts.append({"sentence": sentence.text, "quotes": behind, **verdict})
    return verdicts
