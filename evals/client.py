"""Ask a running app over HTTP, the way the page does."""

import json
from collections.abc import AsyncGenerator

import httpx2

from evidence_engine.services.interface import Json


async def ask(
    client: httpx2.AsyncClient, text: str, visitor: str | None = None
) -> AsyncGenerator[tuple[str, Json]]:
    """The events of the stream as they arrive: ("papers", ...), then ("answer", ...)."""
    headers = {"X-Forwarded-For": visitor} if visitor else None
    async with client.stream("POST", "/v1/ask", json={"text": text}, headers=headers) as answer:
        answer.raise_for_status()
        name = ""
        async for line in answer.aiter_lines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                yield name, json.loads(line.removeprefix("data: "))
