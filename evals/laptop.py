"""Your own documents on a laptop: a database, and Google's stand-in for its login (compose.yaml). A
folder in place of the bucket for the files, and a queue inside the program.

For the lab and the tests. Nothing of it gets into the container of the app.
"""

import asyncio
import logging
import subprocess
from pathlib import Path
from uuid import UUID

import httpx2
import jwt

from evidence_engine.documents.login import NotLoggedInError, Person, person
from evidence_engine.documents.migrate import make_role, migrate
from evidence_engine.documents.work import Reader
from evidence_engine.services.interface import Json

log = logging.getLogger(__name__)

ROOT = Path(__file__).parents[1]
OWNER = "postgresql://postgres:laptop@127.0.0.1:15432/{}"  # {}: the name of a database
APP = "postgresql://app:laptop@127.0.0.1:15432/{}"
PROJECT = "demo-evidence-engine"  # "demo-" is Google's sign for: nothing of this is real
LOGIN = "http://127.0.0.1:9099"
ABOUT = f"{LOGIN}/emulator/v1/projects/{PROJECT}"


def start() -> str:
    """Start both, and bring the tables up to date. Returns why that wasn't possible, or nothing."""
    try:
        done = subprocess.run(
            ["docker", "compose", "up", "--detach", "--wait"],  # noqa: S607 - wherever it is
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return "Docker isn't installed"
    if done.returncode:
        return done.stderr.strip().splitlines()[-1]
    make_role(OWNER.format("evidence"), APP.format("evidence"))
    migrate(OWNER.format("evidence"))
    like_a_new_project()
    return ""


def like_a_new_project() -> None:
    """In every new project at Firebase, Google doesn't tell whether an address has an account. The
    stand-in tells it, until somebody makes this setting."""
    private = {"emailPrivacyConfig": {"enableImprovedEmailPrivacy": True}}
    httpx2.patch(f"{ABOUT}/config", json=private).raise_for_status()


class LaptopLogin:
    """Believes the tokens of the stand-in, although nobody has signed them. So this class must
    never run where a stranger can reach it."""

    async def who(self, token: str) -> Person:
        try:
            claims = jwt.decode(token, options={"verify_signature": False, "verify_exp": True})
        except jwt.PyJWTError as error:
            raise NotLoggedInError(type(error).__name__) from None
        # The address, not the number: if the stand-in forgets an account, whoever signs up again
        # still finds their projects.
        return person(claims | {"sub": claims["email"]})


class Folder:
    """The files on a laptop, each under its name."""

    def __init__(self, path: Path = ROOT / "data" / "files") -> None:
        self._path = path

    async def put(self, name: str, file: bytes) -> None:
        place = self._path / name
        place.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(place.write_bytes, file)

    async def get(self, name: str) -> bytes | None:
        place = self._path / name
        return await asyncio.to_thread(place.read_bytes) if place.exists() else None

    async def delete(self, name: str) -> None:
        (self._path / name).unlink(missing_ok=True)


class HereAndNow:
    """The queue on a laptop: one document after the other, inside the program, and none twice in
    the line. When the program ends, it forgets them. A few minutes later, the next look at their
    project brings them back."""

    def __init__(self, reader: Reader, pause: float = 5.0) -> None:
        """`pause`: seconds before it tries one again."""
        self._reader = reader
        self._pause = pause
        self._line = asyncio.Queue[UUID]()
        self._waiting = set[UUID]()
        self._work: asyncio.Task[None] | None = None

    async def add(self, document: UUID) -> None:
        if document not in self._waiting:
            self._waiting.add(document)
            self._line.put_nowait(document)
        self._work = self._work or asyncio.create_task(self._go())

    async def _go(self) -> None:
        while True:
            document = await self._line.get()
            self._waiting.discard(document)
            try:
                await self._reader.read(document)
            except Exception as error:
                log.warning("a document has to wait", extra={"why": type(error).__name__})
                self._waiting.add(document)
                asyncio.get_running_loop().call_later(self._pause, self._line.put_nowait, document)


async def mails() -> list[Json]:
    """What Google would send by mail, the newest first."""
    async with httpx2.AsyncClient(timeout=5) as client:
        answer = await client.get(f"{ABOUT}/oobCodes")
    known = reversed(answer.json()["oobCodes"])
    return [{"to": m["email"], "about": m["requestType"], "link": m["oobLink"]} for m in known]
