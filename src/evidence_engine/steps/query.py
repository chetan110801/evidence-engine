"""Step 2, query: turn the visitor's sentence into the words that papers use.

A small model writes the query. Code checks it, and has a simpler query of its own for the case
that the model fails: this step can make an answer worse, but it can't prevent one.
"""

import re
from dataclasses import dataclass
from typing import Literal

from evidence_engine import prompts
from evidence_engine.records import Kind, Step
from evidence_engine.services.form import Form, fill_in
from evidence_engine.services.interface import ServiceError, Services

MOST_OPERATORS = 5  # OpenAlex slows down queries with more, and refuses them sooner
MOST_CHARACTERS = 300
MOST_WORDS = 6  # six words joined with OR are five operators

_OPERATOR = re.compile(r"\b(?:AND|OR|NOT)\b")
_SYNONYMS = re.compile(r"\(([^()]+ OR [^()]+)\)")  # "(sleep OR rest)"
_SMALL_WORDS = frozenset(
    "a an and are as at be by did do does for from has have help how in is it its made makes not "
    "of on or our same that the their them there these they this to was we what when where which "
    "who why will with than runs out found everywhere allows causes".split()
)


class QueryForm(Form):
    kind: Literal["claim", "question"]
    query: str


@dataclass(frozen=True)
class Query:
    kind: Kind
    text: str
    by: Literal["model", "code"]


async def by_model(text: str, model: str, step: Step, services: Services) -> Query:
    form = await fill_in(
        QueryForm,
        instructions=prompts.load("query"),
        data={"text": text},
        most_tokens=300,
        model=model,
        step=step,
        services=services,
    )
    query = shorten(" ".join(form.query.split()))
    if not is_good(query):
        raise ServiceError("query: the search can't read what the model wrote")
    return Query(form.kind, query, "model")


def by_code(text: str) -> Query:
    """The visitor's own words joined with OR: more papers, less exact."""
    without_s = re.sub(r"['’]s\b", "", text)
    words = [w for w in re.findall(r"\w[\w-]*", without_s) if w.lower() not in _SMALL_WORDS]
    kept = list(dict.fromkeys(w.lower() for w in words if len(w) > 1))[:MOST_WORDS]
    all_words = " ".join(re.findall(r"\w[\w-]*", text)).lower()  # without signs the search refuses
    kind = "question" if text.rstrip().endswith("?") else "claim"
    return Query(kind, (" OR ".join(kept) or all_words)[:MOST_CHARACTERS], "code")


def shorten(query: str) -> str:
    """The prompt says how many operators are allowed, but models count badly: 2 of the first 10
    real queries had too many. The last synonyms go, always from the longest group."""
    while len(_OPERATOR.findall(query)) > MOST_OPERATORS and (found := _SYNONYMS.findall(query)):
        longest = max(found, key=lambda synonyms: synonyms.count(" OR "))
        query = query.replace(longest, longest.rsplit(" OR ", 1)[0])
    return query


def is_good(query: str) -> bool:
    if not query or len(query) > MOST_CHARACTERS or re.search(r"[*?~“”]", query):
        return False
    if query.count('"') % 2 or len(_OPERATOR.findall(query)) > MOST_OPERATORS:
        return False
    open_brackets = 0
    for sign in re.sub(r'"[^"]*"', "", query):  # brackets inside a fixed term don't count
        open_brackets += (sign == "(") - (sign == ")")
        if open_brackets < 0:
            return False
    return open_brackets == 0
