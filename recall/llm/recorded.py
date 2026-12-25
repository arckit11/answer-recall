"""Replay saved replies by request hash. A missing recording is an error, never a live call."""

import json
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any

from recall.llm.base import LLM, LLMError, Reply, Request, ToolCall, request_hash


def _reply(data: dict[str, Any]) -> Reply:
    calls = tuple(ToolCall(**c) for c in data.pop("tool_calls"))
    return Reply(tool_calls=calls, **data)


class Recorded:
    def __init__(self, path: Path) -> None:
        lines = path.read_text().splitlines() if path.exists() else []
        self.replies = {row["request"]: row["reply"] for row in map(json.loads, lines)}

    def chat(self, request: Request) -> Reply:
        key = request_hash(request)
        if key not in self.replies:
            raise LLMError(f"no recording for request {key}")
        return _reply(dict(self.replies[key]))


class Recorder:
    """Passes calls to a real model and saves them for later replay."""

    def __init__(self, live: LLM, path: Path) -> None:
        self.live = live
        self.path = path
        self.lock = threading.Lock()

    def chat(self, request: Request) -> Reply:
        reply = self.live.chat(request)
        row = {"request": request_hash(request), "reply": asdict(reply)}
        with self.lock, self.path.open("a") as handle:
            handle.write(json.dumps(row) + "\n")
        return reply
