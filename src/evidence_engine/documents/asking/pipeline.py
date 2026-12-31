"""One question to somebody's own documents: steps 3 to 6, as a graph. All ways stand together at
the end of this file, and no model chooses one.

What happens when a part is down depends on what the answer would then be worth:
- Without the reranker we take the order of the search. The answer is perhaps a little worse.
- Without the search by meaning there is no answer. By words alone, too much is missed, and "your
  documents don't say" would be wrong too often.
- Without the language model there is none either.
"""

import asyncio
from collections import Counter
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import Any, cast
from uuid import UUID

from langgraph.errors import NodeError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command

from evidence_engine.documents.asking.answer import AnswerForm, write
from evidence_engine.documents.asking.check import check
from evidence_engine.documents.asking.records import OwnAnswer, Spot, Spots
from evidence_engine.documents.store import Passage, Store, StoreDownError
from evidence_engine.records import Asked, Problem, StepDone
from evidence_engine.services.embed import embed
from evidence_engine.services.interface import Json, OwnServices, ServiceError, UsedUpError
from evidence_engine.services.rerank import rerank
from evidence_engine.waiting import ONCE_MORE, within

# Seconds. One deadline for everything, and a share of it for each step that waits for others.
DEADLINE, FOR_SEARCH, FOR_REORDER, FOR_ANSWER = 25.0, 6.0, 4.0, 15.0
FOUND = 30  # passages that the search brings
READ = 8  # and so many of them the model reads

type Event = StepDone | Spots | OwnAnswer | Problem


@dataclass(frozen=True)
class Request:
    """What every step may use. `login` says who asks: the store shows only what is theirs."""

    run: Asked  # the record. It holds no word of what follows
    question: str
    login: str
    project: UUID
    store: Store
    services: OwnServices
    end: float  # the deadline, on the clock of the event loop


@dataclass(frozen=True)
class State:
    """What one step hands on to the next ones. It begins empty."""

    passages: Sequence[Passage] = ()
    form: AnswerForm = field(default_factory=lambda: AnswerForm(sentences=[], headline=""))


type Around = Runtime[Request]


async def answer(
    run: Asked, question: str, login: str, project: UUID, store: Store, services: OwnServices
) -> AsyncGenerator[Event]:
    """Give out each step when it's done, the places that fit best, and the checked answer."""
    end = asyncio.get_running_loop().time() + DEADLINE
    request = Request(run, question, login, project, store, services, end)
    events = STEPS.astream(State(), context=request, stream_mode="custom")
    # Closed at once when the person leaves: that stops the call that is on its way.
    async with aclosing(cast(AsyncGenerator[Event], events)) as events:
        async for event in events:
            yield event


# ---------------------------------------------------------------- the steps


async def _search(state: State, runtime: Around) -> Json:
    request, run = runtime.context, runtime.context.run
    model = run.embedding_model
    async with within(FOR_SEARCH, "search", run, request.end) as step:
        [meaning] = await embed(
            [request.question], model=model, step=step, services=request.services
        )
        found = await request.store.find(
            request.login, request.project, request.question, meaning, model, FOUND
        )
    runtime.stream_writer(run.done(step, **_counted(found)))
    return {"passages": found}


async def _reorder(state: State, runtime: Around) -> Json:
    request, run = runtime.context, runtime.context.run
    async with within(FOR_REORDER, "reorder", run, request.end) as step:
        best = await rerank(
            request.question,
            [passage.whole for passage in state.passages],
            READ,
            model=run.rerank_model,
            step=step,
            services=request.services,
        )
    passages = [state.passages[n] for n, _ in best]
    _tell(runtime, passages, best=round(best[0][1], 3))
    return {"passages": passages}


async def _answer(state: State, runtime: Around) -> Json:
    request, run = runtime.context, runtime.context.run
    async with within(FOR_ANSWER, "answer", run, request.end) as step:
        form = await write(
            request.question, state.passages, model=run.model, step=step, services=request.services
        )
    runtime.stream_writer(run.done(step, sentences=len(form.sentences)))
    return {"form": form}


async def _check(state: State, runtime: Around) -> None:
    run = runtime.context.run
    with run.step("check") as step:
        checked = check(state.form, state.passages)
    refused = dict(Counter(checked.refused))
    runtime.stream_writer(run.done(step, sentences=len(checked.sentences), refused=refused))
    if refused and not checked.sentences:
        # The model had an answer, and couldn't show it. "Your documents don't say" would be wrong.
        run.problem = "no_answer"
        runtime.stream_writer(Problem(request_id=run.request_id, reason=run.problem))
        return
    run.says = bool(checked.sentences)
    whole = OwnAnswer(
        request_id=run.request_id,
        headline=checked.headline,
        sentences=checked.sentences,
        release=run.release,
        model=run.model,
    )
    runtime.stream_writer(whole)


def _failed(state: State, error: NodeError, runtime: Around) -> Command:
    """A step has failed for good. What now?"""
    failure, run = error.error, runtime.context.run
    if not isinstance(failure, ServiceError | StoreDownError):
        raise failure  # a mistake of ours, and nothing may hide it
    if error.node == "reorder":  # the order of the search is good, too, only less exact
        passages = state.passages[:READ]
        _tell(runtime, passages, best=None)
        return Command(goto="answer", update={"passages": passages})
    until = failure.until if isinstance(failure, UsedUpError) else None
    if isinstance(failure, StoreDownError):
        run.problem, run.steps[-1].problem = "projects_down", str(failure)
    else:
        run.problem = "used_up" if until else "no_answer"
    runtime.stream_writer(run.done(run.steps[-1]))
    runtime.stream_writer(Problem(request_id=run.request_id, reason=run.problem, until=until))
    return Command(goto=END)


def _tell(runtime: Around, passages: Sequence[Passage], best: float | None) -> None:
    """What the model gets to read. `best`: how well the first one fits, says the reranker."""
    run = runtime.context.run
    runtime.stream_writer(run.done(run.steps[-1], **_counted(passages), best=best))
    spots = [Spot.of(passage) for passage in passages]
    runtime.stream_writer(Spots(request_id=run.request_id, spots=spots))


def _counted(passages: Sequence[Passage]) -> dict[str, int]:
    """How many, and which of the two searches has found them. If one of them never brings anything
    that the other one misses, we can do without it."""
    return {
        "passages": len(passages),
        "by_words": sum(p.by_words is not None for p in passages),
        "by_meaning": sum(p.by_meaning is not None for p in passages),
        "documents": len({p.document for p in passages}),
    }


# ---------------------------------------------------------------- the ways


def _ways() -> CompiledStateGraph[State, Request, State, State]:
    graph = StateGraph(State, context_schema=Request)
    # `cast`: LangGraph's types don't know the argument `error` that its documentation shows.
    graph.set_node_defaults(error_handler=cast(Any, _failed))
    graph.add_node("search", _search, retry_policy=ONCE_MORE)
    graph.add_node("reorder", _reorder)
    graph.add_node("answer", _answer, retry_policy=ONCE_MORE)
    graph.add_node("check", _check)

    graph.add_edge(START, "search")
    graph.add_conditional_edges(
        "search", lambda state: "reorder" if state.passages else "check", ["reorder", "check"]
    )
    graph.add_edge("reorder", "answer")
    graph.add_edge("answer", "check")
    graph.add_edge("check", END)
    return graph.compile()  # it saves nothing: a request takes seconds, and its record is ours


STEPS = _ways()  # one for all requests: what belongs to a request comes along with it
