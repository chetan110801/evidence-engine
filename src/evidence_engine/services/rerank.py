"""A second look at what a search has found: a model reads the question and each text together, and
says how well they fit. That's more exact than comparing numbers which were made before anybody had
asked, and too slow for a whole project. So it only sees the best ones.
"""

from collections.abc import Sequence

from evidence_engine.records import Step
from evidence_engine.services.interface import OwnServices, ServiceError


async def rerank(
    question: str,
    texts: Sequence[str],
    most: int,
    *,
    model: str,
    step: Step,
    services: OwnServices,
) -> list[tuple[int, float]]:
    """Which texts fit best (counted from 0), and how well. The best one stands first."""
    body = {
        "model": model,
        "query": question,
        "documents": list(texts),
        "top_n": most,
        "provider": {"data_collection": "deny"},  # as in form.py
    }
    answer = await services.rerank(body)
    step.took(answer.get("usage"))
    try:
        found = {row["index"]: float(row["relevance_score"]) for row in answer["results"]}
    except KeyError, TypeError, ValueError:
        found = {}
    best = sorted(found.items(), key=lambda one: -one[1])[:most]
    if len(best) < min(most, len(texts)) or not found.keys() <= set(range(len(texts))):
        raise ServiceError("rerank: the answer is incomplete")
    return best
