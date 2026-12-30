"""Step 4, prepare: from 25 search results to at most 12 papers worth reading. Plain code.

Copies count once and retracted papers never count. Both are decided here, before the model sees
anything, so no text in an abstract can change it.
"""

import html
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from evidence_engine.records import ReadPaper
from evidence_engine.services.interface import Json

MOST_PAPERS = 12
FEWEST_WORDS, MOST_WORDS = 30, 1000  # shorter is a fragment, longer is a whole text
# Chinese has hardly any spaces, so words alone are no limit, and the model is paid by length.
# The longest abstract we have read so far has 6,249 characters.
MOST_CHARACTERS, MOST_IN_A_TITLE = 10_000, 1000
# A list of what counts, not of what doesn't: a kind we don't know stays out.
PAPER_TYPES = frozenset(
    {"article", "review", "preprint", "letter", "report", "dissertation", "book-chapter", "book"}
)
# The mark of a publisher at the start of a title: "RETRACTED: ...", "[Withdrawn] ...". A paper
# about retractions has none: "Retracted Publications in the Drug Literature".
_RETRACTED = re.compile(
    r"^\W*(?:retracted|withdrawn)(?:\s+article\b\W*|\s*[\]):.]\W*|\s+[-–—]\s+|\W*$)", re.IGNORECASE
)


@dataclass(frozen=True)
class Prepared:
    papers: tuple[ReadPaper, ...]
    retracted: tuple[ReadPaper, ...]
    left_out: dict[str, int]


def prepare(works: Sequence[Json]) -> Prepared:
    left_out: Counter[str] = Counter()
    groups: dict[str, list[ReadPaper]] = {}  # copies of one paper, in the order of the search
    for work in works:
        try:
            if work.get("type") not in PAPER_TYPES or not work.get("title"):
                left_out["not a paper"] += 1
                continue
            paper = _paper(work)
        except AttributeError, KeyError, TypeError, ValueError:
            # Whoever asks about its topic finds it again. It mustn't break all of their answers.
            left_out["unreadable"] += 1
            continue
        groups.setdefault(_same_title(paper.title), []).append(paper)
    if left_out["unreadable"] > len(works) / 2:
        # That's no odd paper any more: their form has changed, and we have to repair it. An answer
        # would rest on the few that chance has left.
        raise ValueError("most of the papers can't be read")

    papers: list[ReadPaper] = []
    retracted: list[ReadPaper] = []
    for copies in groups.values():
        left_out["copy"] += len(copies) - 1
        readable = [p for p in copies if _can_be_read(p.abstract)]
        newest = max(readable or copies, key=lambda p: p.year or 0)
        if any(p.retracted for p in copies):  # one mark is enough for all copies
            retracted.append(newest.model_copy(update={"retracted": True}))
        elif not readable:
            left_out["abstract too short or too long"] += 1
        else:
            papers.append(newest)
    left_out["not among the first 12"] = max(0, len(papers) - MOST_PAPERS)
    kept = {why: number for why, number in left_out.items() if number}
    return Prepared(tuple(papers[:MOST_PAPERS]), tuple(retracted), kept)


def rebuild(index: dict[str, list[int]] | None) -> str:
    """OpenAlex sends an abstract as a list of words with their positions, not as text."""
    places = [(place, word) for word, all_places in (index or {}).items() for place in all_places]
    return " ".join(word for _, word in sorted(places))


def _can_be_read(abstract: str) -> bool:
    words = len(abstract.split())
    return FEWEST_WORDS <= words <= MOST_WORDS and len(abstract) <= MOST_CHARACTERS


def _paper(work: Json) -> ReadPaper:
    source = (work.get("primary_location") or {}).get("source") or {}
    title = re.sub(r"</?[a-zA-Z][^>]*>", "", html.unescape(work["title"][:MOST_IN_A_TITLE]))
    paper = ReadPaper(
        id=work["id"],
        doi=work.get("doi"),
        title=" ".join(title.split()),
        year=work.get("publication_year"),
        journal=source.get("display_name"),
        type=work["type"],
        cited_by=work.get("cited_by_count") or 0,
        # Some old copies carry no mark, only the word in their title.
        retracted=bool(work.get("is_retracted") or _RETRACTED.match(title)),
        abstract=rebuild(work.get("abstract_inverted_index")),
    )
    paper.model_dump_json()  # half an emoji is a text for Python, but nobody can send it
    return paper


def _same_title(title: str) -> str:
    return " ".join(re.findall(r"\w+", _RETRACTED.sub("", title).lower()))
