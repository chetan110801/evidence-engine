"""What the app needs from outside, and the ways in which that can fail.

The seven steps know only this file. Behind it stand the live services, saved answers (evals) or
fakes (tests, load test). Changing the model's provider changes one class and no step.
"""

from datetime import datetime
from typing import Any, Protocol

type Json = dict[str, Any]


class Services(Protocol):
    async def search(self, params: dict[str, str]) -> Json:
        """Ask OpenAlex. Returns its answer as it came."""
        ...

    async def model(self, step: str, body: Json) -> Json:
        """Ask the language model for one step. Returns the answer in the provider's form."""
        ...


class ServiceError(Exception):
    """No usable answer this time."""

    again = True  # asking once more can help


class RefusedError(ServiceError):
    """The request itself is wrong, or a key is."""

    again = False


class UsedUpError(ServiceError):
    """The free searches or the money for the model are used up until a known time."""

    again = False

    def __init__(self, service: str, until: datetime) -> None:
        super().__init__(f"{service}: used up until {until.isoformat(timespec='minutes')}")
        self.until = until
