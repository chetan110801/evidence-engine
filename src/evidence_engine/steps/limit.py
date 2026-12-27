"""Step 1, limit: is the text all right, and has this visitor asked too often?

The limit per visitor is a token bucket. Each visitor starts with 5 requests. Every request takes
one away, and one a minute comes back, up to 5 again. So a few quick questions are fine and a
flood isn't. It lives in memory and forgets when the container stops: the limits that protect the
money sit at the providers.
"""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from evidence_engine.records import Reason

MOST_CHARACTERS = 500
_DAY = 86_400


def wrong_with(text: str) -> Reason | None:
    if not re.search(r"\w", text):  # "???" is as empty as ""
        return "empty"
    return "too_long" if len(text) > MOST_CHARACTERS else None


@dataclass
class _Visitor:
    left: float  # requests this visitor may send right now
    at: float  # when `left` was right
    first: float  # when the day of this visitor began
    today: int = 0


class VisitorLimit:
    def __init__(
        self,
        at_once: int = 5,
        per_minute: float = 1.0,
        per_day: int = 30,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._at_once, self._per_minute, self._per_day = at_once, per_minute, per_day
        self._clock = clock
        self._visitors: dict[str, _Visitor] = {}

    def wait(self, visitor: str) -> float:
        """Seconds until this visitor may ask again. 0: go on, and this request is counted."""
        now = self._clock()
        self._forget(now)
        known = self._visitors.setdefault(visitor, _Visitor(self._at_once, now, now))
        back = (now - known.at) / 60 * self._per_minute
        known.left, known.at = min(self._at_once, known.left + back), now
        if known.today >= self._per_day:
            return known.first + _DAY - now
        if known.left < 1:
            return (1 - known.left) / self._per_minute * 60
        known.left -= 1
        known.today += 1
        return 0.0

    def _forget(self, now: float) -> None:
        """Yesterday's visitors go, so that the memory doesn't grow for ever."""
        old = [name for name, v in self._visitors.items() if now - v.first >= _DAY]
        for name in old:
            del self._visitors[name]
