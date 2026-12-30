"""The files themselves, exactly as somebody has uploaded them. The database only holds what we have
read in them.

In production they lie in a private bucket at Google. Nobody but the app can open it, and no address
of a file ever gets to a browser. On a laptop they lie in a folder (evals/laptop.py).
"""

from typing import Protocol
from urllib.parse import quote

import httpx2

from evidence_engine.documents.google import ask

HOME = "https://storage.googleapis.com"


class Files(Protocol):
    """The name of a file is made of two random numbers: its owner's and its document's."""

    async def put(self, name: str, file: bytes) -> None: ...

    async def get(self, name: str) -> bytes | None:
        """None: there's no such file."""
        ...

    async def delete(self, name: str) -> None:
        """If it's gone already, that's fine."""
        ...


class Bucket:
    """https://docs.cloud.google.com/storage/docs/json_api/v1/objects"""

    def __init__(self, client: httpx2.AsyncClient, bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    async def put(self, name: str, file: bytes) -> None:
        about = {"uploadType": "media", "name": name}
        address = f"{HOME}/upload/storage/v1/b/{self._bucket}/o"
        reply = await ask(self._client, "POST", address, params=about, content=file, seconds=30)
        reply.raise_for_status()  # "not found" would mean: there's no such bucket

    async def get(self, name: str) -> bytes | None:
        reply = await ask(self._client, "GET", self._address(name), params={"alt": "media"})
        return None if reply.status_code == httpx2.codes.NOT_FOUND else reply.content

    async def delete(self, name: str) -> None:
        await ask(self._client, "DELETE", self._address(name))

    def _address(self, name: str) -> str:
        return f"{HOME}/storage/v1/b/{self._bucket}/o/{quote(name, safe='')}"
