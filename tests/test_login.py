"""Who is asking? Tokens as Firebase makes them, signed here with keys of our own, and what a
stranger could send in their place."""

import asyncio
import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta

import httpx2
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from evals.laptop import LaptopLogin
from evidence_engine.documents.login import (
    KEYS,
    QUEUE_KEYS,
    FirebaseLogin,
    LoginDownError,
    NotLoggedInError,
    Person,
    QueueLogin,
)

US = "our-project"


def key_pair(days=14):
    """A private key, and the certificate that Google would show for it."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test")])
    now = datetime.now(UTC)
    made = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=30))
        .not_valid_after(now + timedelta(days=days))
        .sign(key, hashes.SHA256())
    )
    return key, made.public_bytes(serialization.Encoding.PEM).decode()


GOOGLE, SHOWN = key_pair()
STRANGER, _ = key_pair()
OLD, SHOWN_OLD = key_pair(days=-1)


def claims(**other):
    now = int(time.time())
    said = {
        "iss": f"https://securetoken.google.com/{US}",
        "aud": US,
        "sub": "ada",
        "auth_time": now - 60,
        "iat": now - 60,
        "exp": now + 3600,
        "email": "ada@example.com",
        "email_verified": True,
    }
    return {name: value for name, value in (said | other).items() if value is not None}


def token(key=GOOGLE, algorithm="RS256", kid="new", **other):
    named = {"kid": kid} if kid else {}
    return jwt.encode(claims(**other), key, algorithm=algorithm, headers=named)


class Google:
    """Shows its keys, and counts how often somebody asks."""

    def __init__(self, max_age=3600):
        self.keys: dict | list = {"new": SHOWN, "old": SHOWN_OLD}
        self.max_age, self.asked, self.down, self.shows = max_age, 0, False, KEYS

    async def reply(self, request):
        assert str(request.url) == self.shows
        self.asked += 1
        await asyncio.sleep(0.01)
        if self.down:
            return httpx2.Response(503)
        age = {"cache-control": f"public, max-age={self.max_age}, must-revalidate"}
        return httpx2.Response(200, json=self.keys, headers=age)


def check(*tokens, google=None, between=lambda: None, together=False):
    """Checks one token after the other, or all at once. What comes out: a person or an error."""

    async def go():
        shown = google or Google()
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(shown.reply)) as client:
            login = FirebaseLogin(client, US)
            if together:
                return await asyncio.gather(*map(login.who, tokens), return_exceptions=True)
            came = []
            for one in tokens:
                came += await asyncio.gather(login.who(one), return_exceptions=True)
                between()
            return came

    return asyncio.run(go())


def test_a_token_of_google_says_who_somebody_is():
    assert check(token()) == [Person("ada", confirmed=True)]
    # Without a word about the address, or with a text in place of yes: not confirmed.
    unsure = [token(email_verified=said) for said in (False, None, "true")]
    assert check(*unsure) == [Person("ada", confirmed=False)] * 3


FORGED = {
    "signed by somebody else": lambda: token(STRANGER),
    "not signed at all": lambda: token(None, "none"),
    "signed with the public key as if it were a password": lambda: by_hand("HS256", SHOWN),
    "for another app": lambda: token(aud="their-project"),
    "from another place": lambda: token(iss="https://securetoken.google.com/their-project"),
    "too old": lambda: token(exp=int(time.time()) - 60),
    "from the future": lambda: token(iat=int(time.time()) + 60),
    "logged in tomorrow": lambda: token(auth_time=int(time.time()) + 86400),
    "for nobody": lambda: token(sub=""),
    "without a person": lambda: token(sub=None),
    "without an end": lambda: token(exp=None),
    "without a login": lambda: token(auth_time=None),
    "with a key that Google doesn't show": lambda: token(kid="invented"),
    "without the name of a key": lambda: token(kid=None),
    "with a key that has run out": lambda: token(OLD, kid="old"),
    "no token": lambda: "hello",
    "nothing": lambda: "",
    "changed on its way": lambda: changed(token()),
}


def by_hand(algorithm, secret):
    """The library refuses to make this one, a stranger doesn't."""

    def part(what):
        return base64.urlsafe_b64encode(json.dumps(what).encode()).rstrip(b"=")

    text = part({"alg": algorithm, "typ": "JWT", "kid": "new"}) + b"." + part(claims())
    signed = hmac.new(secret.encode(), text, hashlib.sha256).digest()
    return (text + b"." + base64.urlsafe_b64encode(signed).rstrip(b"=")).decode()


def changed(good):
    head, _, sign = good.split(".")
    other = base64.urlsafe_b64encode(json.dumps(claims(sub="bob")).encode()).rstrip(b"=").decode()
    return f"{head}.{other}.{sign}"


@pytest.mark.parametrize("how", FORGED)
def test_what_a_stranger_could_send(how):
    [came] = check(FORGED[how]())
    assert isinstance(came, NotLoggedInError)
    assert "ada" not in str(came)


def test_two_clocks_may_differ_by_some_seconds():
    assert check(token(iat=int(time.time()) + 5, auth_time=int(time.time()) + 5))[0] == Person(
        "ada", confirmed=True
    )


def test_google_is_asked_once_for_all_who_come_at_the_same_moment():
    google = Google()
    came = check(*[token()] * 20, *[token(kid="invented")] * 20, google=google, together=True)
    assert came[:20] == [Person("ada", confirmed=True)] * 20
    assert google.asked == 1  # and an invented key never makes us ask again


def test_new_keys_come_when_google_says_so():
    google = Google(max_age=0)
    key, shown = key_pair()

    def change():
        google.keys = {"newer": shown}

    old, new = token(), token(key, kid="newer")
    first, second, third = check(old, new, old, google=google, between=change)
    assert first == second == Person("ada", confirmed=True)
    assert isinstance(third, NotLoggedInError)  # Google doesn't show that key any more
    assert google.asked == 3


def test_without_google_the_old_keys_go_on_working():
    google = Google(max_age=0)

    def stop():
        google.down = True

    assert check(token(), token(), google=google, between=stop) == [Person("ada", True)] * 2


def test_without_any_key_its_not_the_visitors_mistake(caplog):
    google = Google()
    google.down = True
    came = check(token(), token(), token(), google=google)
    assert all(isinstance(one, LoginDownError) for one in came)
    assert google.asked == 1  # the next try comes some seconds later, not with each visitor
    google.down, google.keys = False, ["something", "else"]
    assert isinstance(check(token(), google=google)[0], LoginDownError)
    assert [r.why for r in caplog.records] == ["HTTPStatusError", "AttributeError"]


def test_a_visitor_who_leaves_during_the_first_question_to_google_stops_nobody_else():
    google = Google()

    async def go():
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(google.reply)) as client:
            login = FirebaseLogin(client, US)
            leaving = asyncio.create_task(login.who(token()))
            await asyncio.sleep(0.001)
            leaving.cancel()
            return await login.who(token())

    assert asyncio.run(go()) == Person("ada", confirmed=True)


def test_the_stand_in_of_the_laptop_takes_unsigned_tokens_and_the_app_doesnt():
    unsigned = token(None, "none")
    assert asyncio.run(LaptopLogin().who(unsigned)) == Person("ada@example.com", confirmed=True)
    assert isinstance(check(unsigned)[0], NotLoggedInError)
    with pytest.raises(NotLoggedInError):
        asyncio.run(LaptopLogin().who(token(None, "none", exp=1)))


HERE, OURS = "https://api.example", "work@our-project.iam.gserviceaccount.com"


def call(**other):
    """A token as Google signs it for a call of our queue."""
    said = {"iss": "https://accounts.google.com", "aud": HERE, "email": OURS, "auth_time": None}
    return token(**said | other)


@pytest.mark.parametrize(
    ("sent", "fine"),
    [
        (call(), True),
        (call(iss="accounts.google.com"), True),
        (call(email="work@their-project.iam.gserviceaccount.com"), False),
        (call(email=None), False),
        (call(email_verified=False), False),
        (call(email_verified=None), False),
        (call(aud="https://their-api.example"), False),
        (call(iss="https://securetoken.google.com/our-project"), False),
        (call(exp=int(time.time()) - 60), False),
        (token(STRANGER, iss="https://accounts.google.com", aud=HERE, email=OURS), False),
        (token(), False),  # somebody who has logged in is a person, and not our queue
        ("", False),
    ],
)
def test_only_our_own_queue_may_call(sent, fine):
    async def go():
        google = Google()
        google.shows = QUEUE_KEYS
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(google.reply)) as client:
            await QueueLogin(client, HERE, OURS).check(sent)

    if fine:
        asyncio.run(go())
    else:
        with pytest.raises(NotLoggedInError):
            asyncio.run(go())
