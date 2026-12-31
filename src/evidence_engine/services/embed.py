"""Texts become numbers for their meaning, their embeddings: a similar meaning gives similar
numbers. So a search finds a passage that answers a question without sharing a word with it.

The numbers of two models have nothing to do with each other. A question and the passages it's
compared with need the same one.
"""

from collections.abc import Sequence

from evidence_engine.records import Step
from evidence_engine.services.interface import OwnServices, ServiceError


async def embed(
    texts: Sequence[str], *, model: str, step: Step, services: OwnServices
) -> list[list[float]]:
    """One list of numbers for each text, in the same order."""
    body = {
        "model": model,
        "input": list(texts),
        "encoding_format": "float",
        "provider": {"data_collection": "deny"},  # as in form.py
    }
    answer = await services.embed(body)
    step.took(answer.get("usage"))
    try:
        found = {row["index"]: row["embedding"] for row in answer["data"]}
        numbers = [found[n] for n in range(len(texts))]
    except KeyError, TypeError:  # a failure can come with status 200, or with a part of them only
        numbers = [[]]
    if not all(numbers):
        raise ServiceError("embed: the answer is incomplete")
    return numbers
