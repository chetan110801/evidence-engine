"""How long we wait for others, and when we ask them once more. The same for questions about papers
and for those to somebody's own documents.

A request has one deadline, and each step that waits for others gets a share of it. LangGraph can
repeat a step and stop it, but it knows no deadline for a whole request. So the time is ours.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from langgraph.types import RetryPolicy

from evidence_engine.records import Measured, Step
from evidence_engine.services.interface import ServiceError

# Repeats happen here and nowhere else: if every layer repeated, calls would multiply. LangGraph
# adds up to a second to the pause, at random: many clients that failed together don't come back
# together.
PAUSE = 0.1
LONGEST_PAUSE = PAUSE + 1.0
ONCE_MORE = RetryPolicy(
    max_attempts=2,
    initial_interval=PAUSE,
    retry_on=lambda error: isinstance(error, ServiceError) and error.again,
)


@asynccontextmanager
async def within(seconds: float, name: str, run: Measured, end: float) -> AsyncGenerator[Step]:
    """A step that waits for others: its line in the record, and its limit. `end` is the deadline of
    the request, on the clock of the event loop. A repeat goes on with both, so there is one only if
    there's time for it."""
    now = asyncio.get_running_loop().time
    with run.step(name) as step:
        end = min(end, now() + seconds - step.so_far())
        try:
            async with asyncio.timeout_at(end):
                yield step
        except TimeoutError:
            step.problem = "out of time"
            error = ServiceError(step.problem)
            error.again = False
            raise error from None
        except ServiceError as error:
            step.problem = str(error)
            error.again = error.again and now() + LONGEST_PAUSE < end
            raise
