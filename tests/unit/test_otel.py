import json
import urllib.request
from typing import Any

import pytest

from recall.ledger import otel

TRACE = {
    "latency_ms": 30,
    "input_tokens": 100,
    "output_tokens": 10,
    "outcome": "answered",
    "snapshot": "S3",
    "steps": [
        {"kind": "model", "name": "turn 1", "latency_ms": 20, "error": None, "input_tokens": 100},
        {"kind": "tool", "name": "search_docs", "latency_ms": 10, "error": "failed"},
    ],
}


def test_nothing_is_sent_unless_the_endpoint_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(otel.ENDPOINT, raising=False)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("sent"))
    assert otel.export(TRACE, "m") is False


def test_steps_become_child_spans(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[Any] = []

    class Ok:
        def __enter__(self) -> "Ok":
            return self

        def __exit__(self, *_: object) -> None:
            return None

    def take(request: urllib.request.Request, timeout: float) -> Ok:
        sent.append(request)
        return Ok()

    monkeypatch.setenv(otel.ENDPOINT, "http://localhost:4318/")
    monkeypatch.setattr(urllib.request, "urlopen", take)
    assert otel.export(TRACE, "m") is True
    assert sent[0].full_url == "http://localhost:4318/v1/traces"
    root, model, tool = json.loads(sent[0].data)["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert model["parentSpanId"] == tool["parentSpanId"] == root["spanId"]
    assert tool["status"]["code"] == otel.ERROR and "status" not in model
    assert int(tool["endTimeUnixNano"]) == int(root["endTimeUnixNano"])


def test_a_dead_collector_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise ConnectionRefusedError

    monkeypatch.setenv(otel.ENDPOINT, "http://localhost:4318")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    assert otel.export(TRACE, "m") is False
