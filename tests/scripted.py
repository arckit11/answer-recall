"""Scripted model replies for tests. These are not results of any model."""

import re
from collections.abc import Callable
from typing import Any

from recall.llm.base import Reply, Request, ToolCall


def call(name: str, **arguments: Any) -> Reply:
    return Reply(tool_calls=(ToolCall(name, arguments),), prompt_tokens=100, output_tokens=10)


def shown_sections(request: Request) -> list[tuple[str, list[int]]]:
    """(section id, sentence numbers) for every section in the latest tool results."""
    text = "\n\n".join(m["content"] for m in request.messages if m["role"] == "tool")
    found = []
    for block in re.split(r"(?m)^(?=Section \d+:)", text):
        head = re.match(r"Section (\d+):", block)
        if head:
            numbers = [int(n) for n in re.findall(r"(?m)^\[(\d+)\]", block)]
            found.append((head[1], numbers))
    return found


def submit(
    *claims: tuple[str, str, list[int]], status: str = "answered", missing: str = ""
) -> Reply:
    body = [
        {"text": text, "citations": [{"section_id": section, "sentences": numbers}]}
        for text, section, numbers in claims
    ]
    return call("submit_answer", status=status, claims=body, missing=missing)


def good_agent(answer: str = "", status: str = "answered") -> Callable[[Request], Reply]:
    """Searches with the question, then cites the first sentence of the first result."""

    def script(request: Request) -> Reply:
        if not any(m["role"] == "tool" for m in request.messages):
            return call("search_docs", query=request.messages[1]["content"])
        section, numbers = shown_sections(request)[0]
        return submit((answer or "As the docs say.", section, numbers[:1]), status=status)

    return script
