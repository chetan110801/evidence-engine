"""The one way in which this app uses a language model: it fills in a form.

The form is a Pydantic class. Its JSON schema goes to the provider, which lets the model write
nothing else, and the same class checks the reply. So a step gets a typed object or an error.
"""

import json
from typing import Any

import langsmith
from pydantic import BaseModel, ConfigDict, ValidationError

from evidence_engine.records import Step
from evidence_engine.services.interface import ServiceError, Services

# LangChain and LangGraph send everything to LangSmith as soon as some variable in the shell asks
# for it. Here, only our own code may decide that.
langsmith.configure(enabled=False)


class Form(BaseModel):
    """The base of all forms: every field is required, and no other is allowed."""

    model_config = ConfigDict(extra="forbid")


async def fill_in[F: Form](
    form: type[F],
    *,
    instructions: str,
    data: dict[str, Any],
    most_tokens: int,
    model: str,
    step: Step,
    services: Services,
) -> F:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": instructions},
            # Text from strangers travels as JSON values, apart from our instructions.
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ],
        "max_tokens": most_tokens,
        "reasoning": {"effort": "none"},  # thinking costs time and money; the evals decide
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": step.name,
                "strict": True,
                "schema": form.model_json_schema(),
            },
        },
        "provider": {
            "require_parameters": True,  # only hosts that support strict forms
            "data_collection": "deny",  # and that don't keep the visitor's text
        },
    }
    answer = await services.model(step.name, body)

    # Count first, check afterwards: a broken reply costs as much as a good one.
    usage = answer.get("usage") or {}
    step.calls += 1
    step.tokens_read += usage.get("prompt_tokens", 0)
    step.tokens_written += usage.get("completion_tokens", 0)
    step.cost += usage.get("cost") or 0.0

    choice = answer["choices"][0]
    if choice.get("finish_reason") != "stop":  # cut off, or refused
        raise ServiceError(f"{step.name}: the model ended with {choice.get('finish_reason')}")
    try:
        return form.model_validate_json((choice.get("message") or {}).get("content") or "")
    except ValidationError:
        # Without its cause, because that repeats what the model wrote: sentences from abstracts,
        # or the visitor's words. An error can end up in a log.
        raise ServiceError(f"{step.name}: the form is broken") from None
