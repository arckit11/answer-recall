"""The one interface every model call goes through."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

Message = dict[str, Any]


class LLMError(Exception):
    """The call itself failed. This is an infrastructure error, not a wrong answer."""


class ContextOverflow(Exception):
    """The prompt reached num_ctx, so the model may not have seen all of it."""


@dataclass(frozen=True)
class Settings:
    model: str
    think: bool | str
    num_ctx: int
    temperature: float
    num_predict: int = 1500


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Request:
    settings: Settings
    messages: list[Message]
    tools: list[dict[str, Any]] | None = None
    schema: dict[str, Any] | None = None
    seed: int = 1


@dataclass(frozen=True)
class Reply:
    content: str = ""
    tool_calls: Sequence[ToolCall] = field(default_factory=tuple)
    prompt_tokens: int = 0
    output_tokens: int = 0
    done_reason: str = "stop"
    latency_ms: int = 0

    def message(self) -> Message:
        """The assistant turn to send back. Thinking text is never kept."""
        calls = [{"function": {"name": c.name, "arguments": c.arguments}} for c in self.tool_calls]
        return {"role": "assistant", "content": self.content} | (
            {"tool_calls": calls} if calls else {}
        )


class LLM(Protocol):
    def chat(self, request: Request) -> Reply: ...


def request_hash(request: Request) -> str:
    text = json.dumps(asdict(request), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def settings_for(role: str, models: dict[str, Any]) -> Settings:
    entry = models[role]
    return Settings(
        model=entry["model"],
        think=entry["think"],
        num_ctx=entry["num_ctx"],
        temperature=float(entry["temperature"]),
        num_predict=models.get("serving", {}).get(role, {}).get("num_predict", 1500),
    )
