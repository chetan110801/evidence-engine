"""Step 3, search: ask OpenAlex for the 25 best papers.

Keyword search in title and abstract, reordered by OpenAlex's own reranker. Retracted papers come
along, marked, because a visitor who has heard of one should see that it was withdrawn.
"""

from dataclasses import dataclass

from evidence_engine.records import Step
from evidence_engine.services.interface import Json, ServiceError, Services

FIELDS = (
    "id,doi,title,publication_year,type,primary_location,cited_by_count,is_retracted,"
    "abstract_inverted_index"
)


@dataclass(frozen=True)
class Found:
    total: int
    works: list[Json]
    incomplete: bool


async def search(query: str, step: Step, services: Services) -> Found:
    answer = await services.search(
        {
            "search.title_and_abstract": query,
            "filter": "has_abstract:true",
            "include_pulled": "true",
            "rerank": "true",
            "per_page": "25",
            "select": FIELDS,
        }
    )
    step.calls += 1
    try:
        meta, works = answer["meta"], list(answer["results"])
        step.cost += meta.get("cost_usd") or 0.0
        return Found(meta["count"], works, incomplete=bool(meta.get("timed_out")))
    except (KeyError, TypeError, AttributeError) as error:
        raise ServiceError("search: the answer has another form than expected") from error
