"""One request from start to end: steps 2 to 6, as a graph.

LangGraph carries it from step to step, repeats a call that failed, and turns to `_failed` when the
repeat fails, too. All ways stand together at the end of this file. No model ever chooses one, so
there is no agent.

The time is ours: LangGraph can stop a single step, but has no deadline for a whole request. The
record is ours, too. After each step the page hears what came out of it (`StepDone`), and that is
taken from the record we keep anyway. So the page can't tell another story than the log.
"""

import asyncio
from collections import Counter
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass
from typing import Any, cast

from langgraph.errors import NodeError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, RetryPolicy

from evidence_engine.records import (
    Answer,
    Kind,
    Numbered,
    Papers,
    Problem,
    ReadPaper,
    Reason,
    Run,
    Step,
    StepDone,
)
from evidence_engine.services.interface import Json, ServiceError, Services, UsedUpError
from evidence_engine.steps import query
from evidence_engine.steps.check import Row, check
from evidence_engine.steps.judge import judge
from evidence_engine.steps.prepare import prepare
from evidence_engine.steps.search import search

# Seconds. One deadline for everything, and a share of it for each step that waits for others.
DEADLINE, FOR_QUERY, FOR_SEARCH, FOR_JUDGE = 25.0, 3.0, 6.0, 15.0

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
# What the page hears when a step fails for good. The query isn't here: without it we go on.
REASONS: dict[str, Reason] = {"search": "search_down", "judge": "no_answer"}

type Event = StepDone | Papers | Answer | Problem


@dataclass(frozen=True)
class Request:
    """What every step may use."""

    run: Run  # the record
    services: Services
    end: float  # the deadline, on the clock of the event loop


@dataclass(frozen=True)
class State:
    """What one step hands on to the next ones. It begins empty."""

    kind: Kind = "claim"
    query: str = ""
    works: Sequence[Json] = ()
    papers: Sequence[ReadPaper] = ()
    rows: Sequence[Row] = ()
    sentences: Sequence[tuple[str, Sequence[int]]] = ()


type Around = Runtime[Request]


async def answer(run: Run, services: Services) -> AsyncGenerator[Event]:
    """Fill in the run. Give out each step when it's done, the papers after step 4, and the
    checked answer at the end."""
    request = Request(run, services, end=asyncio.get_running_loop().time() + DEADLINE)
    events = STEPS.astream(State(), context=request, stream_mode="custom")
    # Closed at once when the visitor leaves: that stops the call that is on its way.
    async with aclosing(cast(AsyncGenerator[Event], events)) as events:
        async for event in events:
            yield event


@asynccontextmanager
async def _within(seconds: float, name: str, request: Request) -> AsyncGenerator[Step]:
    """A step that waits for others: its line in the record, and its limit. A repeat goes on with
    both, so there is one only if there's time for it."""
    now = asyncio.get_running_loop().time
    with request.run.step(name) as step:
        end = min(request.end, now() + seconds - step.so_far())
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


# ---------------------------------------------------------------- the steps


async def _query(state: State, runtime: Around) -> Json:
    request, run = runtime.context, runtime.context.run
    async with _within(FOR_QUERY, "query", request) as step:
        wanted = await query.by_model(run.text, run.model, step, request.services)
    return _wants(wanted, runtime)


def _wants(wanted: query.Query, runtime: Around) -> Json:
    run = runtime.context.run
    run.kind, run.query, run.query_by = wanted.kind, wanted.text, wanted.by
    runtime.stream_writer(run.steps[-1].done(kind=run.kind, query=run.query, by=run.query_by))
    return {"kind": wanted.kind, "query": wanted.text}


async def _search(state: State, runtime: Around) -> Json:
    request, run = runtime.context, runtime.context.run
    async with _within(FOR_SEARCH, "search", request) as step:
        found = await search(state.query, step, request.services)
    run.found, run.incomplete = found.total, found.incomplete
    runtime.stream_writer(
        step.done(found=found.total, best=len(found.works), incomplete=found.incomplete)
    )
    return {"works": found.works}


async def _prepare(state: State, runtime: Around) -> Json:
    run = runtime.context.run
    with run.step("prepare") as step:
        ready = prepare(state.works)
    run.given = [p.without_text() for p in ready.papers]
    run.retracted = [p.without_text() for p in ready.retracted]
    run.left_out = ready.left_out
    runtime.stream_writer(
        step.done(kept=len(run.given), retracted=len(run.retracted), left_out=run.left_out)
    )
    papers = Papers(
        request_id=run.request_id,
        kind=state.kind,
        papers=[
            Numbered(n=n, **p.model_dump(exclude={"link"})) for n, p in enumerate(run.given, 1)
        ],
        retracted=run.retracted,
        incomplete=run.incomplete,
    )
    runtime.stream_writer(papers)
    return {"papers": ready.papers}


async def _judge(state: State, runtime: Around) -> Json:
    request, run = runtime.context, runtime.context.run
    async with _within(FOR_JUDGE, "judge", request) as step:
        form = await judge(run.text, state.kind, state.papers, run.model, step, request.services)
    run.form = Counter(row.stance for row in form.papers) | {"sentences": len(form.answer)}
    runtime.stream_writer(step.done(**run.form))
    return {"rows": form.papers, "sentences": [(row.text, row.papers) for row in form.answer]}


async def _check(state: State, runtime: Around) -> None:
    run = runtime.context.run
    with run.step("check") as step:
        checked = check(state.kind, state.papers, state.rows, state.sentences)
    run.label = checked.label
    run.judgements, run.sentences = list(checked.judgements), list(checked.sentences)
    run.dropped = list(checked.dropped)
    # How much was refused, and why. The refused text itself stays in our record: the visitor
    # reads only what passed.
    refused = [d.model_dump(exclude={"text"}) for d in run.dropped]
    runtime.stream_writer(
        step.done(quotes=len(run.judgements), sentences=len(run.sentences), refused=refused)
    )
    whole = Answer(
        request_id=run.request_id,
        kind=state.kind,
        label=run.label,
        supports=run.supports,
        contradicts=run.contradicts,
        judgements=run.judgements,
        sentences=run.sentences,
        release=run.release,
        model=run.model,
    )
    runtime.stream_writer(whole)


def _failed(state: State, error: NodeError, runtime: Around) -> Command:
    """A step has failed for good. What now?"""
    failure, run = error.error, runtime.context.run
    if not isinstance(failure, ServiceError):
        raise failure  # a mistake of ours, and nothing may hide it
    if error.node == "query":  # the visitor's own words find papers, too, only less exactly
        return Command(goto="search", update=_wants(query.by_code(run.text), runtime))
    # No papers or no judge means no answer: a model never fills the gap from memory.
    until = failure.until if isinstance(failure, UsedUpError) else None
    run.problem = "used_up" if until else REASONS[error.node]
    runtime.stream_writer(run.steps[-1].done())
    runtime.stream_writer(Problem(request_id=run.request_id, reason=run.problem, until=until))
    return Command(goto=END)


# ---------------------------------------------------------------- the ways


def _ways() -> CompiledStateGraph[State, Request, State, State]:
    graph = StateGraph(State, context_schema=Request)
    # `cast`: LangGraph's types don't know the argument `error` that its documentation shows.
    graph.set_node_defaults(error_handler=cast(Any, _failed))
    graph.add_node("query", _query)
    graph.add_node("search", _search, retry_policy=ONCE_MORE)
    graph.add_node("prepare", _prepare)
    graph.add_node("judge", _judge, retry_policy=ONCE_MORE)
    graph.add_node("check", _check)

    graph.add_edge(START, "query")
    graph.add_edge("query", "search")
    graph.add_edge("search", "prepare")
    graph.add_conditional_edges(
        "prepare", lambda state: "judge" if state.papers else "check", ["judge", "check"]
    )
    graph.add_edge("judge", "check")
    graph.add_edge("check", END)
    return graph.compile()  # it saves nothing: a request takes seconds, and its record is ours


STEPS = _ways()  # one for all requests: what belongs to a request comes along with it
