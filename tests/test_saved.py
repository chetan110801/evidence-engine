"""Saved answers: used only for exactly the request they belong to."""

import asyncio

import pytest

from evidence_engine.services.saved import (
    ChangedRequestError,
    Exchange,
    SavedServices,
    fingerprint,
)
from tests.fakes import FakeServices


def exchange(step, request, answer):
    return Exchange(step=step, request=fingerprint(request), by="live", answer=answer)


def test_a_saved_answer_needs_no_service():
    services = SavedServices([exchange("search", {"q": "moon"}, {"found": 1})])
    assert asyncio.run(services.search({"q": "moon"})) == {"found": 1}


def test_another_request_stops_the_replay():
    services = SavedServices([exchange("judge", {"prompt": "old"}, {})], FakeServices(judge=[{}]))
    with pytest.raises(ChangedRequestError, match="judge"):
        asyncio.run(services.model("judge", {"prompt": "new"}))


def test_a_repeated_request_gets_its_second_answer_the_second_time():
    saved = [exchange("judge", {}, {"n": 1}), exchange("judge", {}, {"n": 2})]
    services = SavedServices(saved)

    async def three_times():
        return [await services.model("judge", {}) for _ in range(3)]

    assert asyncio.run(three_times()) == [{"n": 1}, {"n": 2}, {"n": 2}]


def test_chosen_steps_are_asked_again_and_kept():
    live = FakeServices(judge=[{"new": True}])
    saved = [exchange("search", {}, {"old": True}), exchange("judge", {}, {"old": True})]
    services = SavedServices(saved, live, frozenset({"judge"}))

    async def both():
        return await services.search({}), await services.model("judge", {})

    assert asyncio.run(both()) == ({"old": True}, {"new": True})
    assert [e.step for e in services.exchanges] == ["search", "judge"]
    assert live.times("search") == 0
