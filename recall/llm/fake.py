"""A scripted model for tests. It never pretends to be a result: runs using it are flagged."""

from collections.abc import Callable

from recall.llm.base import Reply, Request


class FakeLLM:
    def __init__(self, script: Callable[[Request], Reply] | list[Reply]) -> None:
        self.script = script
        self.requests: list[Request] = []

    def chat(self, request: Request) -> Reply:
        self.requests.append(request)
        if callable(self.script):
            return self.script(request)
        if not self.script:
            raise AssertionError("the fake model was asked for more replies than scripted")
        return self.script.pop(0)
