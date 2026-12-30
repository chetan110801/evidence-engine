"""How we ask Google's services for something: the bucket (files.py) and the queue (work.py).

Plain HTTP with the client that the app has open anyway. It's four calls in all, and Google's
packages for them would bring a second HTTP library and gRPC along.
"""

import asyncio

import httpx2

# Every container at Google can ask this address who it is. No key lies anywhere.
# https://docs.cloud.google.com/run/docs/container-contract
WHO_WE_ARE = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
)
PAUSES = (0.3, 1.5)  # seconds before a second and a third try
AGAIN = {408, 429, 500, 502, 503, 504}  # https://docs.cloud.google.com/storage/docs/retry-strategy


class GoogleDownError(Exception):
    """The files or the queue can't be reached."""


async def ask(
    client: httpx2.AsyncClient,
    method: str,
    address: str,
    *,
    params: dict[str, str] | None = None,
    content: bytes | None = None,
    json: object = None,
    seconds: float = 10.0,
) -> httpx2.Response:
    """The reply, or GoogleDownError. "Not found" is a reply. Whatever comes through here must be
    fine to do twice: after a broken connection, nobody knows whether it was done."""
    for pause in (*PAUSES, None):
        try:
            token = await client.get(WHO_WE_ARE, headers={"Metadata-Flavor": "Google"}, timeout=5)
            token.raise_for_status()
            sign = {"Authorization": f"Bearer {token.json()['access_token']}"}
            reply = await client.request(
                method,
                address,
                params=params,
                content=content,
                json=json,
                headers=sign,
                timeout=seconds,
            )
            if reply.status_code == httpx2.codes.NOT_FOUND:
                return reply
            reply.raise_for_status()
            return reply
        except httpx2.HTTPStatusError as error:
            why = f"HTTP {error.response.status_code}"
            again = error.response.status_code in AGAIN
        except httpx2.TransportError as error:
            why, again = type(error).__name__, True
        if pause is None or not again:
            break
        await asyncio.sleep(pause)
    # Not the whole error: it holds the address, and with it the name of somebody's file.
    raise GoogleDownError(why)
