"""Step 1: what isn't answered at all, and who has to wait."""

import pytest

from evidence_engine.steps.limit import VisitorLimit, wrong_with


@pytest.mark.parametrize(
    ("text", "wrong"),
    [("", "empty"), (" \n", "empty"), ("?!", "empty"), ("x" * 501, "too_long"), ("x" * 500, None)],
)
def test_text(text, wrong):
    assert wrong_with(text) == wrong


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_a_few_quick_requests_are_fine_and_a_flood_is_not():
    clock = Clock()
    limit = VisitorLimit(at_once=5, per_minute=1, clock=clock)
    assert [limit.wait("a") for _ in range(5)] == [0] * 5
    assert limit.wait("a") == 60  # the next one comes back after a minute
    assert limit.wait("b") == 0  # nobody waits because of somebody else

    clock.now = 60
    assert limit.wait("a") == 0
    assert limit.wait("a") == 60


def test_a_day_has_a_limit_too_and_then_begins_again():
    clock = Clock()
    limit = VisitorLimit(at_once=5, per_minute=1, per_day=30, clock=clock)
    for _ in range(30):
        assert limit.wait("a") == 0
        clock.now += 60
    assert limit.wait("a") == 86_400 - 30 * 60  # refused, although the minute is over
    clock.now = 86_400
    assert limit.wait("a") == 0


def test_yesterdays_visitors_are_forgotten():
    clock = Clock()
    limit = VisitorLimit(clock=clock)
    limit.wait("a")
    clock.now = 86_400
    limit.wait("b")
    assert list(limit._visitors) == ["b"]
