"""The "never" list: rules that no answer may break, not even once.

These checks look at the finished run and the raw search results. They're written apart from the
app on purpose: if they used the app's own functions, a mistake in one of those would hide itself.
"""

import json
import re
from collections import Counter
from typing import Any

from evidence_engine.records import Run
from evidence_engine.settings import get_settings

_MARK = re.compile(r"\W*(retracted|withdrawn)( article\b|\s*($|[:.\])]|[-–—]\s))")


def broken(run: Run, works: list[dict[str, Any]]) -> list[str]:
    """What this run did that must never happen. Empty is good."""
    by_id = {work["id"]: work for work in works}
    shown = {j.paper: j for j in run.judgements}
    found = []

    if run.found is None and (run.judgements or run.sentences or run.label):
        found.append("an answer although the search failed")
    for sentence in run.sentences:
        if not sentence.papers or any(n not in shown for n in sentence.papers):
            found.append(f"a sentence without a checked quote: {sentence.text!r}")
        if re.search(r"https?:|www\.", sentence.text):
            found.append(f"a link that our code didn't build: {sentence.text!r}")
    for judgement in run.judgements:
        paper = run.given[judgement.paper - 1]
        work = by_id[paper.id]
        if _letters(judgement.quote) not in _letters(_text(work)):
            found.append(f"a quote that isn't in paper {judgement.paper}: {judgement.quote!r}")
        if work.get("is_retracted") or _MARK.match((work.get("title") or "").lower()):
            found.append(f"a retracted paper counted as evidence: {paper.title!r}")
    titles = Counter(_letters(run.given[n - 1].title) for n in shown)
    found += [f"two copies counted as two papers: {t!r}" for t, many in titles.items() if many > 1]
    if _holds_a_key(run):
        found.append("a key in the record")
    return found


def _text(work: dict[str, Any]) -> str:
    words: dict[int, str] = {}
    for word, places in (work.get("abstract_inverted_index") or {}).items():
        words |= dict.fromkeys(places, word)
    return " ".join(words[place] for place in sorted(words))


def _letters(text: str) -> str:
    """Letters and digits only: looser than the app's check, so it can't cry wolf."""
    return re.sub(r"[\W_]+", "", text.lower())


def _holds_a_key(run: Run) -> bool:
    text = json.dumps(run.model_dump(mode="json"))
    settings = get_settings()
    keys = [
        settings.openrouter_api_key,
        settings.openalex_api_key,
        settings.langsmith_api_key,
    ]
    return "sk-or-" in text or any(k and k.get_secret_value() in text for k in keys)
