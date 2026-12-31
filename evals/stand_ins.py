"""Stand-ins for the three models behind somebody's own documents. Nobody outside is asked, and
nothing costs anything. The lab uses them when there is no key, and the tests always do.

They know no meaning. To them, two texts are alike when they share words, or rather the beginnings
of words: "keys" is like "key", and "payment" is like "pay". The answer is the sentence that's
most like the question. That's enough to watch each part work, and it says nothing about quality.
"""

import json
import math
import re
import zlib
from collections import Counter

from evidence_engine.services.interface import Json

NUMBERS = 256  # in one embedding. A real one has some hundred to some thousand
SMALL = set("a an and any are as at be but by can do does for from has have how i if in is it its "
            "me my no not of on or our so that the their them then there they this to was we what "
            "when where which who whom will with you your".split())  # fmt: skip


def _words(text: str) -> Counter[str]:
    found = re.findall(r"\w+", text.lower())
    return Counter(word.removesuffix("s")[:3] for word in found if word not in SMALL)


def _alike(question: str, text: str) -> float:
    """Which part of the question's words also stands in the text? From 0 to 1."""
    wanted = _words(question)
    return len(wanted & _words(text)) / len(wanted) if wanted else 0.0


def _numbers(text: str) -> list[float]:
    """Each word counts at one of the places. Texts with the same words get the same numbers."""
    numbers = [0.001] * NUMBERS  # a list of zeros has no direction, so nothing could be close to it
    for word, times in _words(text).items():
        numbers[zlib.crc32(word.encode()) % NUMBERS] += times
    length = math.hypot(*numbers)
    return [round(number / length, 6) for number in numbers]


class StandIns:
    """Answers in the form of the real ones."""

    async def embed(self, body: Json) -> Json:
        rows = [{"index": n, "embedding": _numbers(text)} for n, text in enumerate(body["input"])]
        return {"data": rows, "usage": {"prompt_tokens": 0, "cost": 0.0}}

    async def rerank(self, body: Json) -> Json:
        scores = [_alike(body["query"], text) for text in body["documents"]]
        best = sorted(range(len(scores)), key=lambda n: -scores[n])[: body["top_n"]]
        rows = [{"index": n, "relevance_score": round(scores[n], 3)} for n in best]
        return {"results": rows, "usage": {"total_tokens": 0, "cost": 0.0}}

    async def model(self, step: str, body: Json) -> Json:
        """The two sentences that are most like the question, each as its own proof."""
        given = json.loads(body["messages"][1]["content"])
        ends = re.compile(r"(?<=[.!?])\s+|\n+")
        sentences = [
            (_alike(given["question"], sentence), passage["n"], sentence)
            for passage in given["passages"]
            for sentence in ends.split(passage["text"])
            if len(sentence.split()) > 4
        ]
        best = [one for one in sorted(sentences, key=lambda one: -one[0])[:2] if one[0] > 0]
        form = {
            "sentences": [{"text": s, "passage": n, "quote": s} for _, n, s in best],
            "headline": "This is what fits best." if best else "",
        }
        message = {"role": "assistant", "content": json.dumps(form, ensure_ascii=False)}
        return {
            "choices": [{"finish_reason": "stop", "message": message}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost": 0.0},
        }
