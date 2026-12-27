"""Saved answers in place of the live services: the same result every time, and no cost.

Every saved answer belongs to one exact request and is stored with its fingerprint. If our code
sends something else now, the replay stops. It never uses an answer to an old request.
"""

import hashlib
import json
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable

from pydantic import BaseModel

from evidence_engine.services.interface import Json, Services

ALL_STEPS = frozenset({"query", "search", "judge"})


class ChangedRequestError(Exception):
    """Our code sends something else than it did when the answer was saved."""


class Exchange(BaseModel):
    step: str
    request: str  # its fingerprint
    by: str  # who answered: "live", or "hand" for a reply a person wrote
    seconds: float = 0.0  # how long the live answer took
    answer: Json


def fingerprint(request: Json | dict[str, str]) -> str:
    text = json.dumps(request, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class SavedServices:
    """Answers from `saved`, except for the steps in `ask_again`, which go to `live`.

    Everything that was answered is in `exchanges` afterwards, ready to be saved.
    """

    def __init__(
        self,
        saved: Iterable[Exchange],
        live: Services | None = None,
        ask_again: frozenset[str] = frozenset(),
    ) -> None:
        self.exchanges: list[Exchange] = []
        self._saved = list(saved)
        self._live = live
        self._ask_again = ask_again
        self._used: Counter[str] = Counter()

    async def search(self, params: dict[str, str]) -> Json:
        return await self._answer("search", params, lambda live: live.search(params))

    async def model(self, step: str, body: Json) -> Json:
        return await self._answer(step, body, lambda live: live.model(step, body))

    async def _answer(
        self, step: str, request: Json, ask: Callable[[Services], Awaitable[Json]]
    ) -> Json:
        mark = fingerprint(request)
        if self._live is not None and step in self._ask_again:
            start = time.perf_counter()
            answer = await ask(self._live)
            took = round(time.perf_counter() - start, 3)
            exchange = Exchange(step=step, request=mark, by="live", seconds=took, answer=answer)
        else:
            matching = [e for e in self._saved if e.step == step and e.request == mark]
            if not matching:
                raise ChangedRequestError(f"{step}: the request has changed, it is now {mark}")
            # The same request can have been sent twice: a broken form, then a good one.
            exchange = matching[min(self._used[mark], len(matching) - 1)]
            self._used[mark] += 1
        self.exchanges.append(exchange)
        return exchange.answer
