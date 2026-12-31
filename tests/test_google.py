"""How we ask Google's bucket and its queue: the right address, our own sign, and patience."""

import asyncio
import json
from uuid import UUID

import httpx2
import pytest

from evidence_engine.documents import google
from evidence_engine.documents.files import Bucket
from evidence_engine.documents.google import GoogleDownError
from evidence_engine.documents.work import CloudTasks

OWNER = "7b0e4a52-0000-4000-8000-000000000001"
NAME = f"{OWNER}/7b0e4a52-0000-4000-8000-000000000002"


class Google:
    """Says who we are, and gives the next reply from a list. An error in it is raised."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.asked = []

    async def reply(self, request):
        if request.url.host == "metadata.google.internal":
            assert request.headers["metadata-flavor"] == "Google"
            return httpx2.Response(200, json={"access_token": "ours", "expires_in": 3599})
        assert request.headers["authorization"] == "Bearer ours"
        self.asked.append(request)
        given = self.replies.pop(0)
        if isinstance(given, Exception):
            raise given
        return given


@pytest.fixture(autouse=True)
def _no_pauses(monkeypatch):
    monkeypatch.setattr(google, "PAUSES", [0 for _ in google.PAUSES])


def with_google(there, work):
    async def go():
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(there.reply)) as client:
            return await work(client)

    return asyncio.run(go())


def bucket(there, work):
    return with_google(there, lambda client: work(Bucket(client, "our-files")))


OK, NOT_THERE, BUSY = (lambda s=s: httpx2.Response(s, content=b"a file") for s in (200, 404, 503))


def test_a_file_goes_in_comes_back_and_goes():
    there = Google(OK(), OK(), httpx2.Response(204))

    async def life(files):
        await files.put(NAME, b"a file")
        got = await files.get(NAME)
        await files.delete(NAME)
        return got

    assert bucket(there, life) == b"a file"
    put, get, delete = there.asked
    api, name = "https://storage.googleapis.com", NAME.replace("/", "%2F")
    assert put.method == "POST"
    assert str(put.url) == f"{api}/upload/storage/v1/b/our-files/o?uploadType=media&name={name}"
    assert put.content == b"a file"
    assert (get.method, str(get.url)) == (
        "GET",
        f"{api}/storage/v1/b/our-files/o/{name}?alt=media",
    )
    assert (delete.method, str(delete.url)) == ("DELETE", f"{api}/storage/v1/b/our-files/o/{name}")


def test_a_file_that_isnt_there():
    assert bucket(Google(NOT_THERE()), lambda files: files.get(NAME)) is None
    bucket(Google(NOT_THERE()), lambda files: files.delete(NAME))  # that's what we wanted
    with pytest.raises(httpx2.HTTPStatusError):  # but to put one there, there has to be a bucket
        bucket(Google(NOT_THERE()), lambda files: files.put(NAME, b"a file"))


@pytest.mark.parametrize(
    ("replies", "asked", "comes"),
    [
        ([BUSY(), OK()], 2, True),
        ([httpx2.ConnectError("no way"), httpx2.ReadTimeout("slow"), OK()], 3, True),
        ([BUSY(), BUSY(), BUSY(), OK()], 3, False),
        ([httpx2.Response(403), OK()], 1, False),  # asking again wouldn't change that
    ],
)
def test_how_often_we_ask(replies, asked, comes):
    there = Google(*replies)
    if comes:
        assert bucket(there, lambda files: files.get(NAME)) == b"a file"
    else:
        with pytest.raises(GoogleDownError) as error:
            bucket(there, lambda files: files.get(NAME))
        assert OWNER not in str(error.value)
        assert error.value.__cause__ is error.value.__context__ is None
    assert len(there.asked) == asked


def test_the_queue_gets_the_number_of_a_document_and_nothing_else():
    there = Google(OK())
    queue = "projects/ours/locations/asia-southeast1/queues/reading"
    document = UUID(NAME.partition("/")[2])

    async def add(client):
        await CloudTasks(client, queue, "https://api.example", "work@ours").add(document)

    with_google(there, add)
    [call] = there.asked
    assert (call.method, str(call.url)) == (
        "POST",
        f"https://cloudtasks.googleapis.com/v2/{queue}/tasks",
    )
    assert json.loads(call.content) == {
        "task": {
            "httpRequest": {
                "url": f"https://api.example/v1/work/{document}",
                "oidcToken": {
                    "serviceAccountEmail": "work@ours",
                    "audience": "https://api.example",
                },
            },
            "dispatchDeadline": "300s",
        }
    }
