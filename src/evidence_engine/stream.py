"""What all questions have in common, whether they go to papers or to somebody's own documents: the
limit before them (step 1), the stream in which the page hears of each step, and behind them the
line in the log and the trace.

The stream is made of Server-Sent Events: `step` after each step, and at the end `answer` or
`problem`. What comes in between depends on the question.
"""

import logging
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import aclosing
from datetime import UTC, datetime, timedelta

from fastapi.sse import ServerSentEvent
from pydantic import BaseModel

from evidence_engine.logs import request_id
from evidence_engine.records import Asked, Problem, Run, StepDone
from evidence_engine.services.traces import Traces
from evidence_engine.steps.limit import wrong_with
from evidence_engine.steps.record import record

log = logging.getLogger(__name__)

# The names that the page knows. A renamed class must not change them.
NAMES: Mapping[type, str] = {StepDone: "step", Problem: "problem"}


async def stream(
    run: Run | Asked,
    text: str,
    *,
    wait: Callable[[], float],
    answer: Callable[[], AsyncGenerator[BaseModel]],
    names: Mapping[type, str],
    traces: Traces | None,
) -> AsyncGenerator[ServerSentEvent]:
    """`wait`: how many seconds this person has to wait. If it's none, that counts the question.
    `answer`: steps 2 to 6. `names`: under which name the page knows each of its events."""
    names = {**NAMES, **names}
    request_id.set(run.request_id)
    answered = False
    try:
        with run.step("limit") as step:
            wrong = wrong_with(text)
            seconds = 0.0 if wrong else wait()
        yield _event(run.done(step, characters=len(text)), names)
        if wrong or seconds:
            run.problem = wrong or "slow_down"
            until = datetime.now(UTC) + timedelta(seconds=seconds) if seconds else None
            problem = Problem(request_id=run.request_id, reason=run.problem, until=until)
            yield _event(problem, names)
            return
        async with aclosing(answer()) as events:
            async for event in events:
                answered = names[type(event)] == "answer"
                yield _event(event, names)
    except Exception:  # a bug of ours: the visitor gets a sentence, we get the traceback
        log.exception("the request broke")
        run.problem = "broken"
        yield _event(Problem(request_id=run.request_id, reason=run.problem), names)
    finally:  # also when the visitor closes the page: then this function is stopped here
        run.left = not answered and run.problem is None
        record(run)
        if traces:
            await traces.send(run)


def _event(event: BaseModel, names: Mapping[type, str]) -> ServerSentEvent:
    """Written here, not by FastAPI later: what can't be sent then breaks where we notice it."""
    return ServerSentEvent(event=names[type(event)], raw_data=event.model_dump_json())
