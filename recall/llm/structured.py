"""One structured reply: ask with a JSON schema, then validate it anyway."""

from typing import Any

from pydantic import BaseModel, ValidationError

from recall.llm.base import LLM, Request, Settings


class BadReply(Exception):
    """The model answered, but not in the shape asked for, or was cut off."""


def ask[Model: BaseModel](
    llm: LLM,
    settings: Settings,
    system: str,
    user: str,
    shape: type[Model],
    seed: int = 1,
) -> tuple[Model, dict[str, Any]]:
    """Returns the parsed reply and its token usage.

    A bad reply is sent back once with what was wrong with it, as a bad tool call is.
    """
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0, "latency_ms": 0}
    problem = ""
    for attempt in range(2):
        reply = llm.chat(
            Request(settings, list(messages), schema=shape.model_json_schema(), seed=seed + attempt)
        )
        usage["input_tokens"] += reply.prompt_tokens
        usage["output_tokens"] += reply.output_tokens
        usage["latency_ms"] += reply.latency_ms
        usage["calls"] += 1
        if reply.done_reason == "length":
            problem = "cut off by length"
            continue
        try:
            return shape.model_validate_json(reply.content), usage
        except ValidationError as error:
            problem = str(error)[:400]
            messages += [
                {"role": "assistant", "content": reply.content[:2000]},
                {
                    "role": "user",
                    "content": f"That reply was not valid: {problem}\nReply again with JSON that "
                    "has every field, each of the type asked for.",
                },
            ]
    raise BadReply(problem)
