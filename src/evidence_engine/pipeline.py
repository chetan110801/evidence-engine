"""One request from start to end: steps 2 to 6, in a fixed order.

This is the only place that knows the order, the deadline and the repeats. There is no agent: the
order never depends on what a step returns, so ordinary code decides it.
"""

import asyncio
import random
from collections.abc import AsyncIterator, Awaitable, Callable

from evidence_engine.records import Answer, Numbered, Papers, Problem, Reason, Run
from evidence_engine.services.interface import RefusedError, ServiceError, Services, UsedUpError
from evidence_engine.steps import query
from evidence_engine.steps.check import check
from evidence_engine.steps.judge import judge
from evidence_engine.steps.prepare import prepare
from evidence_engine.steps.search import search

# Seconds. One deadline for everything, and a share of it for each step that waits for others.
DEADLINE, FOR_QUERY, FOR_SEARCH, FOR_JUDGE = 25.0, 3.0, 6.0, 15.0


async def answer(run: Run, services: Services) -> AsyncIterator[Papers | Answer | Problem]:
    """Fill in the run, and give out the papers first and the checked answer afterwards."""
    clock = asyncio.get_running_loop().time
    end = clock() + DEADLINE

    async def within[T](seconds: float, call: Callable[[], Awaitable[T]], *, repeat: bool) -> T:
        """Repeats happen here and nowhere else: if every layer repeated, calls would multiply."""
        try:
            async with asyncio.timeout_at(min(end, clock() + seconds)):
                try:
                    return await call()
                except RefusedError, UsedUpError:
                    raise  # asking again changes nothing
                except ServiceError:
                    if not repeat:
                        raise
                # A short pause of random length: many clients that failed together don't come
                # back together.
                await asyncio.sleep(random.uniform(0.1, 0.5))  # noqa: S311 - not a secret
                return await call()
        except TimeoutError as error:
            raise ServiceError("out of time") from error

    def problem(error: ServiceError, otherwise: Reason) -> Problem:
        used_up = isinstance(error, UsedUpError)
        reason: Reason = "used_up" if used_up else otherwise
        run.problem = reason
        until = error.until if isinstance(error, UsedUpError) else None
        return Problem(request_id=run.request_id, reason=reason, until=until)

    failed: Problem | None = None

    with run.step("query") as step:
        try:
            wanted = await within(
                FOR_QUERY,
                lambda: query.by_model(run.text, run.model, step, services),
                repeat=False,
            )
        except ServiceError:
            wanted = query.by_code(run.text)
    run.kind, run.query, run.query_by = wanted.kind, wanted.text, wanted.by

    with run.step("search") as step:
        try:
            found = await within(
                FOR_SEARCH, lambda: search(wanted.text, step, services), repeat=True
            )
        except ServiceError as error:
            failed = problem(error, "search_down")
    if failed:  # no papers, no answer: the model never fills the gap from memory
        yield failed
        return
    run.found, run.incomplete = found.total, found.incomplete

    with run.step("prepare"):
        ready = prepare(found.works)
    run.given = [p.without_text() for p in ready.papers]
    run.retracted = [p.without_text() for p in ready.retracted]
    run.left_out = ready.left_out
    yield Papers(
        request_id=run.request_id,
        kind=wanted.kind,
        papers=[
            Numbered(n=n, **p.model_dump(exclude={"link"})) for n, p in enumerate(run.given, 1)
        ],
        retracted=run.retracted,
        incomplete=run.incomplete,
    )

    rows, sentences = [], []
    if ready.papers:
        with run.step("judge") as step:
            try:
                form = await within(
                    FOR_JUDGE,
                    lambda: judge(run.text, wanted.kind, ready.papers, run.model, step, services),
                    repeat=True,
                )
                rows, sentences = form.papers, [(row.text, row.papers) for row in form.answer]
            except ServiceError as error:
                failed = problem(error, "no_answer")
        if failed:
            yield failed
            return

    with run.step("check"):
        checked = check(wanted.kind, ready.papers, rows, sentences)
    run.label = checked.label
    run.judgements, run.sentences = list(checked.judgements), list(checked.sentences)
    run.dropped = list(checked.dropped)
    yield Answer(
        request_id=run.request_id,
        kind=wanted.kind,
        label=run.label,
        supports=run.supports,
        contradicts=run.contradicts,
        judgements=run.judgements,
        sentences=run.sentences,
        release=run.release,
        how={
            "query": run.query,
            "query_by": run.query_by,
            "found": run.found,
            "read": len(run.given),
            "dropped": len(run.dropped),
            "seconds": run.seconds,
            "cost": run.cost,
            "model": run.model,
        },
    )
