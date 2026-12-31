"""A trace of each question for LangSmith: a tree with a line for every step, its time, its tokens,
its cost, and in numbers what came out of it.

It's computed from the record, like the steps on the page. So it can't tell another story than our
log, and nothing leaves that isn't named in this file. The visitor's words aren't, nor anything
that shows what they were: no search, no title, no quote, no sentence. They stand in our own log,
under the number of the request. What somebody asks their own documents doesn't stand there either.

LangChain could send traces without any code of ours. But even with its inputs and outputs hidden,
they hold the text of every error, and a provider's error can repeat the question.
"""

import logging
import time
import uuid
from collections import Counter
from datetime import datetime, timedelta

import anyio
import httpx2

from evidence_engine.records import Asked, Run, Step
from evidence_engine.services.interface import Json
from evidence_engine.settings import Settings

# Seconds. The visitor has the answer by then. But the request goes on for as long, and a server
# has room for only so many.
MOST_TIME = 2.0
PAUSE = 60.0  # after a failure, the next questions don't try at all

# LangSmith's words for a step. The others are a "chain".
KINDS = {"query": "llm", "judge": "llm", "answer": "llm", "search": "retriever"}
KINDS |= {"reorder": "retriever"}

log = logging.getLogger(__name__)


class Traces:
    """Sends them, if there is a key. A failure costs a trace and never an answer."""

    def __init__(self, client: httpx2.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._quiet_until = 0.0

    async def send(self, run: Run | Asked) -> None:
        """Before the request ends: after it, Cloud Run takes the processor away."""
        key = self._settings.langsmith_api_key
        if key is None or not wanted(run) or time.monotonic() < self._quiet_until:
            return
        try:
            # `shield`: a visitor who has left stops everything else, but not this.
            with anyio.fail_after(MOST_TIME, shield=True):
                answer = await self._client.post(
                    f"{self._settings.langsmith_endpoint}/api/v1/runs/batch",
                    headers={"x-api-key": key.get_secret_value()},
                    json={"post": trace(run, self._settings.langsmith_project)},
                )
            why = None if answer.is_success else f"HTTP {answer.status_code}"
        except Exception as error:  # only its kind: its text can hold the key
            why = type(error).__name__
        # One line in the log, also if a hundred fail at once.
        if why and time.monotonic() >= self._quiet_until:
            self._quiet_until = time.monotonic() + PAUSE
            log.warning("no trace", extra={"why": why})


def wanted(run: Run | Asked) -> bool:
    """A question that step 1 turns away has no trace: a flood of them would use up the month."""
    return len(run.steps) > 1


def trace(run: Run | Asked, project: str) -> list[Json]:
    """The question, and below it each step."""
    about: Json = {"request_id": run.request_id, "release": run.release, "model": run.model}
    about |= {"left": run.left}
    if isinstance(run, Run):
        name, about = "question", about | {"kind": run.kind}
        given = {"characters": len(run.text)}
        came_out = {
            "label": run.label,
            "supports": run.supports,
            "contradicts": run.contradicts,
            "sentences": len(run.sentences),
        }
    else:
        name, given = "question to own documents", run.out.get("limit", {})
        about |= {"embedding_model": run.embedding_model, "rerank_model": run.rerank_model}
        came_out = {"says": run.says}
    question = _line(project, name, "chain", run.time, run.seconds) | {
        "inputs": given,
        "outputs": came_out,
        "extra": {"metadata": about},
    }
    if run.problem:
        question["error"] = run.problem

    lines, began = [question], run.time
    for step in run.steps:  # one after the other, so each one begins where the last one ended
        line = _line(project, step.name, KINDS.get(step.name, "chain"), began, step.seconds)
        line["parent_run_id"] = line["trace_id"] = question["id"]
        line["dotted_order"] = f"{question['dotted_order']}.{line['dotted_order']}"
        line["outputs"] = _came_out(run, step.name)
        line["extra"] = {"metadata": _took(run, step)}
        if _failed(run, step):
            line["error"] = step.problem or run.problem
        lines.append(line)
        began += timedelta(seconds=step.seconds)
    return lines


def _line(project: str, name: str, kind: str, began: datetime, seconds: float) -> Json:
    """What LangSmith wants to know of every line. Its place in the tree is its time and its id,
    behind those of the lines above it."""
    number = str(uuid.uuid7())
    return {
        "id": number,
        "trace_id": number,
        "dotted_order": f"{began:%Y%m%dT%H%M%S%fZ}{number}",
        "session_name": project,
        "name": name,
        "run_type": kind,
        "start_time": began.isoformat(),
        "end_time": (began + timedelta(seconds=seconds)).isoformat(),
        "inputs": {},
    }


def _came_out(run: Run | Asked, step: str) -> Json:
    """In numbers, and in words that stand in our code."""
    if isinstance(run, Asked):
        return run.out.get(step, {})
    match step:
        case "query":
            return {"kind": run.kind, "by": run.query_by}
        case "search":
            return {"found": run.found, "incomplete": run.incomplete}
        case "prepare":
            kept = {"kept": len(run.given), "retracted": len(run.retracted)}
            return kept | {"left_out": run.left_out}
        case "judge":
            return dict(run.form)
        case "check":
            passed = {"quotes": len(run.judgements), "sentences": len(run.sentences)}
            return passed | {"refused": Counter(dropped.why for dropped in run.dropped)}
    return {}


def _took(run: Run | Asked, step: Step) -> Json:
    usage: Json = {"total_cost": step.cost}
    about: Json = {"calls": step.calls, "usage_metadata": usage}
    if KINDS.get(step.name) == "llm":
        about |= {"ls_provider": "openrouter", "ls_model_name": run.model, "ls_model_type": "chat"}
        usage |= {
            "input_tokens": step.tokens_read,
            "output_tokens": step.tokens_written,
            "total_tokens": step.tokens_read + step.tokens_written,
        }
    if step.problem and not _failed(run, step):
        about["repeated_because"] = step.problem
    return about


def _failed(run: Run | Asked, step: Step) -> bool:
    """For good, and not only at the first try. Without the model's query a request goes on, and
    without the reranker, too. After any other failure it ends."""
    if isinstance(run, Run) and step.name == "query" and run.query_by:
        return run.query_by == "code"
    if step.name == "reorder":  # nobody asks it twice
        return step.problem is not None
    return run.problem is not None and step is run.steps[-1]
