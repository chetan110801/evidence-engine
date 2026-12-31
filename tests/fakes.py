"""Stand-ins for the outside services: no network, no waiting, the same answer every time."""

import asyncio
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any, NamedTuple, Self, cast

import httpx2
from fastapi import FastAPI

from evals.stand_ins import StandIns
from evidence_engine.services.interface import Json
from evidence_engine.settings import Settings

MODEL = Settings().embedding_model

FILLER = "Word " + "word " * 39  # makes a text long enough to count as an abstract


def work(n: int = 1, abstract: str = "", **other: Any) -> Json:
    """A search result in OpenAlex's form: the abstract is a list of words with their places."""
    places: dict[str, list[int]] = {}
    for place, word in enumerate(f"{abstract} {FILLER}".split()):
        places.setdefault(word, []).append(place)
    return {
        "id": f"https://openalex.org/W{n}",
        "doi": f"https://doi.org/10.5555/{n}",
        "title": f"Paper {n}",
        "publication_year": 2020,
        "type": "article",
        "primary_location": {"source": {"display_name": "Journal of Tests"}},
        "cited_by_count": n,
        "is_retracted": False,
        "abstract_inverted_index": places,
    } | other


def found(*works: Json, **meta: Any) -> Json:
    return {
        "meta": {"count": len(works), "cost_usd": 0.002, "timed_out": False} | meta,
        "results": list(works),
    }


def reply(form: Json | str, finish: str = "stop", cost: float = 0.001) -> Json:
    """A model's answer in OpenRouter's form."""
    content = form if isinstance(form, str) else json.dumps(form)
    message = {"role": "assistant", "content": content}
    return {
        "choices": [{"finish_reason": finish, "message": message}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 10, "cost": cost},
    }


def whole(answer: Json) -> Json:
    """The same with all that a real provider sends. LangChain's client takes nothing less."""
    head = {"id": "gen-1", "object": "chat.completion", "created": 1, "model": "a/model"}
    choices = [{"index": 0} | choice for choice in answer["choices"]]
    usage = {"total_tokens": 110} | answer["usage"]
    return head | {"system_fingerprint": None, "choices": choices, "usage": usage}


class Asked(NamedTuple):
    path: str
    headers: dict[str, str]
    body: Any


class Provider(ThreadingHTTPServer):
    """A pretend provider on this laptop. It gives these answers in order, the last one again and
    again, and keeps what it was asked. A number: it thinks for so many seconds, and then gives the
    answer before it. An exception: it hangs up."""

    def __init__(self, *answers: httpx2.Response | Exception | float) -> None:
        super().__init__(("127.0.0.1", 0), _Answering)
        self.url = f"http://127.0.0.1:{self.server_port}/v1"
        self.answers, self.asked = answers, list[Asked]()

    def __enter__(self) -> Self:
        Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Somebody hung up while we were thinking. That's what some tests want."""

    def server_close(self) -> None:  # at the end of a `with`
        self.shutdown()
        super().server_close()


class _Answering(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.do_POST()

    def do_POST(self) -> None:
        provider = cast(Provider, self.server)
        sent = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.loads(sent) if sent.startswith(b"{") else sent
        provider.asked.append(Asked(self.path, dict(self.headers), body))
        n = min(len(provider.asked), len(provider.answers)) - 1
        answer = provider.answers[n]
        if isinstance(answer, float):
            time.sleep(answer)
            answer = provider.answers[n - 1]
        if len(provider.asked) > 9:  # or a mistake would make a test endless
            answer = httpx2.Response(400)
        if not isinstance(answer, httpx2.Response):
            self.close_connection = True
            return
        self.send_response(answer.status_code)
        headers = dict(answer.headers) | {"content-length": str(len(answer.content))}
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(answer.content)

    def log_message(self, format: str, *args: object) -> None:
        """Nothing to say."""


async def visit(app: FastAPI, text: str, leaves_at: str = "") -> list[tuple[str, float]]:
    """A visitor beneath HTTP: which events arrive, and when. At one of them they close the
    page."""
    body = json.dumps({"text": text}).encode()
    question: list[Json] = [{"type": "http.request", "body": body, "more_body": False}]
    gone, came = asyncio.Event(), list[tuple[str, float]]()

    async def receive() -> Json:
        if question:
            return question.pop()
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message: Any) -> None:
        for name in re.findall(rb"^event: (\w+)", message.get("body", b""), re.MULTILINE):
            came.append((name.decode(), time.perf_counter()))
            if name.decode() == leaves_at:
                gone.set()

    address = {"method": "POST", "path": "/v1/ask", "raw_path": b"/v1/ask", "query_string": b""}
    headers = {"headers": [(b"content-type", b"application/json")], "client": ("1.2.3.4", 5)}
    version = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "scheme": "http"}
    async with asyncio.timeout(5), app.router.lifespan_context(app):
        await app(address | headers | version, receive, send)
    return [*came, ("end", time.perf_counter())]


class FakeServices:
    """Gives each step its answers in order; the last one stays. An exception is raised."""

    def __init__(self, **answers: list[Json | Exception]) -> None:
        self._answers = answers
        self.asked: list[tuple[str, Json]] = []

    async def search(self, params: dict[str, str]) -> Json:
        return await self.model("search", params)

    async def model(self, step: str, body: Json) -> Json:
        self.asked.append((step, body))
        answers = self._answers[step]
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def times(self, step: str) -> int:
        return sum(name == step for name, _ in self.asked)


class OwnFakes(FakeServices):
    """The same for somebody's own documents. A step without answers has a stand-in, as in the
    lab."""

    async def embed(self, body: Json) -> Json:
        return await self.model("embed", body)

    async def rerank(self, body: Json) -> Json:
        return await self.model("rerank", body)

    async def model(self, step: str, body: Json) -> Json:
        if step in self._answers:
            return await super().model(step, body)
        self.asked.append((step, body))
        match step:
            case "embed":
                return await StandIns().embed(body)
            case "rerank":
                return await StandIns().rerank(body)
        return await StandIns().model(step, body)


RESULT = "The poses had no effect on testosterone in our 200 participants"


def one_paper(**other: list[Json | Exception]) -> FakeServices:
    """A request that goes well: one paper, and its result contradicts the claim."""
    answers: dict[str, list[Json | Exception]] = {
        "query": [reply({"kind": "claim", "query": '"power posing" AND testosterone'})],
        "search": [found(work(1, f"We tested power posing. {RESULT}."))],
        "judge": [
            reply(
                {
                    "papers": [{"n": 1, "stance": "contradicts", "quote": RESULT}],
                    "answer": [{"text": "One study found no effect.", "papers": [1]}],
                }
            )
        ],
    }
    return FakeServices(**(answers | other))
