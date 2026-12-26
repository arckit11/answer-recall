"""Ollama's HTTP API, the same on the laptop and on Kaggle. Uses only the standard library."""

import json
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from recall.llm.base import ContextOverflow, LLMError, Reply, Request, ToolCall

LOCAL_HOST = "http://127.0.0.1:11434"


def body(request: Request) -> dict[str, Any]:
    s = request.settings
    data: dict[str, Any] = {
        "model": s.model,
        "messages": request.messages,
        "stream": False,
        "think": s.think,
        # Without this Ollama silently drops the start of a long prompt.
        "truncate": False,
        "options": {
            # num_ctx is always sent: the default is 4K on small GPUs.
            "num_ctx": s.num_ctx,
            "temperature": s.temperature,
            "seed": request.seed,
            "num_predict": s.num_predict,
        },
    }
    if request.tools:
        data["tools"] = request.tools
    if request.schema:
        data["format"] = request.schema
    return data


def parse(response: dict[str, Any], num_ctx: int, latency_ms: int) -> Reply:
    prompt_tokens = int(response.get("prompt_eval_count") or 0)
    if prompt_tokens >= num_ctx:
        raise ContextOverflow(f"prompt used {prompt_tokens} of {num_ctx} tokens")
    message = response.get("message") or {}
    calls = []
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        arguments = function.get("arguments")
        calls.append(
            ToolCall(str(function.get("name")), arguments if isinstance(arguments, dict) else {})
        )
    return Reply(
        content=str(message.get("content") or ""),
        tool_calls=tuple(calls),
        prompt_tokens=prompt_tokens,
        output_tokens=int(response.get("eval_count") or 0),
        done_reason=str(response.get("done_reason") or ""),
        latency_ms=latency_ms,
    )


class Ollama:
    """One or more servers. Each request goes to the server with the fewest in flight."""

    def __init__(self, hosts: list[str] | None = None, timeout: int = 600) -> None:
        self.hosts = hosts or [LOCAL_HOST]
        self.timeout = timeout
        self.busy = [0] * len(self.hosts)
        self.lock = threading.Lock()

    def post(self, host: str, path: str, data: dict[str, Any] | None) -> dict[str, Any]:
        payload = None if data is None else json.dumps(data).encode()
        request = urllib.request.Request(
            host + path, data=payload, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result: dict[str, Any] = json.loads(response.read())
                return result
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:500]
            if "context" in detail.lower() and "exceed" in detail.lower():
                raise ContextOverflow(detail) from error
            # The server's own parser failing on what the model wrote is the model's error,
            # and its message does not say "tool call" as the agent loop expects.
            if "XML syntax error" in detail:
                raise LLMError(f"tool call could not be parsed: {detail}") from error
            raise LLMError(f"{path} returned {error.code}: {detail}") from error
        except (OSError, ValueError) as error:
            raise LLMError(f"{path} failed: {error}") from error

    def chat(self, request: Request) -> Reply:
        with self.lock:
            index = min(range(len(self.hosts)), key=lambda i: self.busy[i])
            self.busy[index] += 1
        try:
            started = time.monotonic()
            response = self.post(self.hosts[index], "/api/chat", body(request))
            latency = int((time.monotonic() - started) * 1000)
        finally:
            with self.lock:
                self.busy[index] -= 1
        return parse(response, request.settings.num_ctx, latency)

    def digest(self, model: str) -> str:
        for entry in self.post(self.hosts[0], "/api/tags", None).get("models", []):
            if entry["name"] == model:
                return str(entry["digest"])
        raise LLMError(f"model {model} is not installed")
