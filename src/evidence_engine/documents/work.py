"""What happens to a document after its upload, while nobody waits for it: get the file, read it,
store its passages, and then find numbers for the meaning of each (services/embed.py).

A queue calls for it. It promises to call at least once, so a call may come twice, late, or while
another one is still at work. The rows of the database sort that out (store.py): one reads, the
others find nothing to do. And whoever is late can't write any more.

The two halves are apart, because the second one needs somebody outside. If that one is down, the
file isn't read again. And after a change of the model, the second half alone runs for a document
that was read long ago.
"""

import asyncio
import logging
import time
from contextlib import suppress
from itertools import batched
from typing import Protocol
from uuid import UUID

import httpx2

from evidence_engine.documents import reading
from evidence_engine.documents.files import Files
from evidence_engine.documents.google import GoogleDownError, ask
from evidence_engine.documents.store import Job, Passage, Store, StoreDownError
from evidence_engine.records import Step
from evidence_engine.services.embed import embed
from evidence_engine.services.interface import OwnServices

log = logging.getLogger(__name__)

NOTHING = reading.Read(0, 0, [])
AT_ONCE = 100  # passages in one call to the embedding model, about 40,000 tokens
CALLS = 4  # at the same moment. A book needs about four
PATIENCE = "300s"  # longer than the longest reading. After that, Google takes its call for lost


class Queue(Protocol):
    async def add(self, document: UUID) -> None:
        """Soon, somebody calls Reader.read for it. After a failure, once more, a bit later."""
        ...


class CloudTasks:
    """Google's queue. For each document it calls an address of ours, POST /v1/work/{document}, and
    if the reply isn't "done", it calls again later. It signs its call (login.py, QueueLogin).
    https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks"""

    def __init__(self, client: httpx2.AsyncClient, queue: str, address: str, account: str) -> None:
        """`queue`: its whole name, projects/.../locations/.../queues/...
        `address`: where the API is. `account`: the one at Google that signs the calls."""
        self._client = client
        self._tasks = f"https://cloudtasks.googleapis.com/v2/{queue}/tasks"
        self._address = address
        self._account = account

    async def add(self, document: UUID) -> None:
        call = {
            "url": f"{self._address}/v1/work/{document}",
            "oidcToken": {"serviceAccountEmail": self._account, "audience": self._address},
        }
        task = {"httpRequest": call, "dispatchDeadline": PATIENCE}
        reply = await ask(self._client, "POST", self._tasks, json={"task": task})
        reply.raise_for_status()


class Reader:
    def __init__(self, store: Store, files: Files, services: OwnServices, model: str) -> None:
        """`model` makes the embeddings."""
        self._store = store
        self._files = files
        self._services = services
        self._model = model

    async def read(self, document: UUID) -> None:
        """If this returns, there's nothing left to do. If it fails, somebody has to try again."""
        job = await self._store.begin_reading(document)
        if job is not None:
            await self._read_file(job)
        await self._embed(document)

    async def _read_file(self, job: Job) -> None:
        began = time.perf_counter()
        try:
            state, problem, got = await self._read(job)
        except BaseException:  # something of ours is down, or the whole program ends
            with suppress(StoreDownError):
                await self._store.put_back(job)
            raise
        # The record of a file. No name, no owner, no word of what stands in it.
        record = {
            "document": str(job.document),
            "kind": job.kind,
            "bytes": job.bytes,
            "pages": got.pages,
            "pictures": got.pictures,
            "passages": len(got.passages),
            "state": state,
            "problem": problem,
            "try": job.tries,
            "seconds": round(time.perf_counter() - began, 2),
        }
        log.info("read a document", extra={"file": record})
        await empty_trash(self._store, self._files)

    async def _read(self, job: Job) -> tuple[str, str | None, reading.Read]:
        """What has become of it, why it failed, and what came out."""
        file = await self._files.get(job.file)
        if file is None:  # its upload has ended in the middle
            return await self._store.fail_reading(job, "lost"), "lost", NOTHING
        try:
            got = await reading.read(file, job.pages_left)
        except reading.NotReadError as error:
            problem = str(error)
        except reading.ReaderBrokenError as error:
            log.error("the reader broke", extra={"where": str(error)})
            problem = "our_mistake"  # and it would break again, so nobody tries it again
        else:
            state = await self._store.finish_reading(job, got.pages, got.pictures, got.passages)
            return state, "too_many_pages" if state == "failed" else None, got
        return await self._store.fail_reading(job, problem), problem, NOTHING

    async def _embed(self, document: UUID) -> None:
        """What has its numbers already is left alone. So after a failure we go on where we were,
        and pay for no passage twice."""
        missing = await self._store.without_embedding(document, self._model)
        if not missing:
            return
        step, kept = Step(name="embed"), 0
        try:
            for calls in batched(batched(missing, AT_ONCE, strict=False), CALLS, strict=False):
                work = [self._embed_some(document, passages, step) for passages in calls]
                # If one of them fails, the others may still end: they're paid already.
                done = await asyncio.gather(*work, return_exceptions=True)
                kept += sum(one for one in done if not isinstance(one, BaseException))
                for one in done:
                    if isinstance(one, BaseException):
                        raise one
        finally:
            record = {
                "document": str(document),
                "passages": len(missing),
                "embedded": kept,
                "model": self._model,
                "tokens": step.tokens_read,
                "cost": round(step.cost, 6),
                "seconds": round(step.so_far(), 2),
            }
            log.info("embedded a document", extra={"file": record})

    async def _embed_some(self, document: UUID, passages: tuple[Passage, ...], step: Step) -> int:
        texts = [passage.whole for passage in passages]
        numbers = await embed(texts, model=self._model, step=step, services=self._services)
        places = [passage.place for passage in passages]
        found = dict(zip(places, numbers, strict=True))
        await self._store.keep_embeddings(document, self._model, found)
        return len(found)


async def empty_trash(store: Store, files: Files) -> None:
    """The files of deleted documents. What can't go now stays in the list until the next time."""
    try:
        names = await store.trash()
        if not names:
            return
        tried = await asyncio.gather(*map(files.delete, names), return_exceptions=True)
        gone = [name for name, error in zip(names, tried, strict=True) if error is None]
        await store.out_of_trash(gone)
        if len(gone) < len(names):
            raise GoogleDownError(f"{len(names) - len(gone)} files are still there")
    except (GoogleDownError, StoreDownError) as error:
        log.warning("the trash isn't empty", extra={"why": f"{type(error).__name__}: {error}"})
