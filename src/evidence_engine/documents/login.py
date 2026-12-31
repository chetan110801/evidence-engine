"""Who is asking? The page sends a login token that Google has signed, and this file checks it. The
queue signs its calls as well (work.py).

People log in at Google's Firebase, never at our API: we don't see a password. The token says for
one hour who somebody is. The rules of this check are Google's own:
https://firebase.google.com/docs/auth/admin/verify-id-tokens
"""

import logging
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, cast

import anyio
import httpx2
import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.x509 import Certificate, load_pem_x509_certificate

log = logging.getLogger(__name__)

KEYS = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
# https://developers.google.com/identity/gsi/web/guides/verify-google-id-token
QUEUE_KEYS = "https://www.googleapis.com/oauth2/v1/certs"
NEEDED = ["exp", "iat", "aud", "iss", "sub", "auth_time"]
CLOCKS = 10  # seconds by which Google's clock and ours may differ
PAUSE = 5.0  # seconds until the next try, after Google's keys didn't come


class NotLoggedInError(Exception):
    """This token doesn't say who somebody is, so they have to log in."""


class LoginDownError(Exception):
    """We can't get Google's keys, so we can't check anybody. That's no mistake of the visitor."""


@dataclass(frozen=True)
class Person:
    login: str  # the number that Firebase gives them. More we don't know about anybody
    confirmed: bool  # the address is theirs: they opened our mail, or came with Google's login


class Login(Protocol):
    async def who(self, token: str) -> Person: ...


def person(claims: dict[str, Any]) -> Person:
    """What a token says about somebody, after its check."""
    if not claims["sub"] or claims["auth_time"] > time.time() + CLOCKS:
        raise NotLoggedInError("nobody, or somebody from the future")
    return Person(login=claims["sub"], confirmed=claims.get("email_verified") is True)


class FirebaseLogin:
    def __init__(self, client: httpx2.AsyncClient, project: str) -> None:
        issuer = f"https://securetoken.google.com/{project}"
        self._google = _Google(client, KEYS, [issuer], project)

    async def who(self, token: str) -> Person:
        return person(await self._google.claims(token, NEEDED))


class QueueLogin:
    """Does this call come from our own queue? Its headers would say so, but anybody can write
    those. Only the token is proof."""

    def __init__(self, client: httpx2.AsyncClient, address: str, account: str) -> None:
        issuers = ["https://accounts.google.com", "accounts.google.com"]  # Google uses both
        self._google = _Google(client, QUEUE_KEYS, issuers, address)
        self._account = account

    async def check(self, token: str) -> None:
        claims = await self._google.claims(token, ["exp", "iat", "aud", "iss", "email"])
        if claims["email"] != self._account or claims.get("email_verified") is not True:
            raise NotLoggedInError("another account at Google")


class _Google:
    """Checks a token with Google's public keys. Google isn't asked about anybody: only the keys
    come from there, every few hours."""

    def __init__(
        self, client: httpx2.AsyncClient, keys: str, issuers: list[str], audience: str
    ) -> None:
        self._client = client
        self._keys = keys
        self._issuers = issuers
        self._audience = audience
        self._known: dict[str, Certificate] = {}
        self._ask_again = 0.0
        self._one_at_a_time = anyio.Lock()

    async def claims(self, token: str, needed: list[str]) -> dict[str, Any]:
        try:
            certificate = await self._certificate(jwt.get_unverified_header(token).get("kid"))
            return jwt.decode(
                token,
                cast(RSAPublicKey, certificate.public_key()),  # RS256 refuses every other kind
                algorithms=["RS256"],  # never the one that the token names: that could be "none"
                audience=self._audience,  # made for us, and not for somebody else
                issuer=self._issuers,
                leeway=CLOCKS,
                options={"require": needed},
            )
        except jwt.PyJWTError as error:
            raise NotLoggedInError(type(error).__name__) from None

    async def _certificate(self, name: str | None) -> Certificate:
        """A key counts until its certificate ends. New ones come as soon as Google says so. If they
        don't come, the old ones go on working."""
        if time.monotonic() >= self._ask_again:
            async with self._one_at_a_time:  # whoever comes meanwhile waits for the same reply
                if time.monotonic() >= self._ask_again:
                    await self._fetch()
        if not self._known:
            raise LoginDownError("no keys")
        known = self._known.get(name or "")
        if known is None or known.not_valid_after_utc <= datetime.now(UTC):
            raise NotLoggedInError("signed with a key that isn't Google's")
        return known

    async def _fetch(self) -> None:
        try:
            answer = await self._client.get(self._keys, timeout=5)
            answer.raise_for_status()
            texts: dict[str, str] = answer.json()
            self._known = {
                name: load_pem_x509_certificate(text.encode()) for name, text in texts.items()
            }
        except (httpx2.HTTPError, ValueError, AttributeError) as error:
            self._ask_again = time.monotonic() + PAUSE
            about = {"why": type(error).__name__, "old_keys": len(self._known)}
            log.warning("Google's keys didn't come", extra=about)
            return
        age = re.search(r"max-age=(\d+)", answer.headers.get("cache-control", ""))
        self._ask_again = time.monotonic() + (int(age[1]) if age else 3600)
