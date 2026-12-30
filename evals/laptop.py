"""Your own documents on a laptop: a database, and Google's stand-in for its login (compose.yaml).

For the lab and the tests. Nothing of it gets into the container of the app.
"""

import subprocess
from pathlib import Path

import httpx2
import jwt

from evidence_engine.documents.login import NotLoggedInError, Person, person
from evidence_engine.documents.migrate import make_role, migrate
from evidence_engine.services.interface import Json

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


async def mails() -> list[Json]:
    """What Google would send by mail, the newest first."""
    async with httpx2.AsyncClient(timeout=5) as client:
        answer = await client.get(f"{ABOUT}/oobCodes")
    known = reversed(answer.json()["oobCodes"])
    return [{"to": m["email"], "about": m["requestType"], "link": m["oobLink"]} for m in known]
