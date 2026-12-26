"""Send a finished trace as OpenTelemetry spans, if OTEL_EXPORTER_OTLP_ENDPOINT is set.

Off by default. It speaks OTLP over HTTP with JSON, so it needs no extra library. Traces record
how long each step took but not when, so start times are laid end to end from the finish.
"""

import json
import logging
import os
import secrets
import time
import urllib.request
from typing import Any

ENDPOINT = "OTEL_EXPORTER_OTLP_ENDPOINT"
ERROR = 2
log = logging.getLogger(__name__)
Data = dict[str, Any]


def _attributes(values: Data) -> list[Data]:
    out = []
    for key, value in values.items():
        if value is None:
            continue
        kind = "intValue" if isinstance(value, int) else "stringValue"
        out.append({"key": key, "value": {kind: str(value)}})
    return out


def payload(trace: Data, model: str, finished_ns: int) -> Data:
    """One span for the answer and one under it for each step."""
    trace_id, root_id = secrets.token_hex(16), secrets.token_hex(8)
    started = finished_ns - int(trace["latency_ms"]) * 1_000_000

    def span(name: str, begin: int, end: int, attributes: Data, **extra: Any) -> Data:
        return {
            "traceId": trace_id,
            "spanId": secrets.token_hex(8),
            "name": name,
            "kind": 1,
            "startTimeUnixNano": str(begin),
            "endTimeUnixNano": str(end),
            "attributes": _attributes(attributes),
            **extra,
        }

    root = span(
        "answer",
        started,
        finished_ns,
        {
            "gen_ai.request.model": model,
            "gen_ai.usage.input_tokens": trace["input_tokens"],
            "gen_ai.usage.output_tokens": trace["output_tokens"],
            "recall.outcome": trace["outcome"],
            "recall.snapshot": trace["snapshot"],
        },
    )
    root["spanId"] = root_id
    spans, clock = [root], started
    for step in trace["steps"]:
        end = clock + int(step["latency_ms"]) * 1_000_000
        extra: Data = {"parentSpanId": root_id}
        if step.get("error"):
            extra["status"] = {"code": ERROR, "message": str(step["error"])[:300]}
        usage = {
            "gen_ai.usage.input_tokens": step.get("input_tokens"),
            "gen_ai.usage.output_tokens": step.get("output_tokens"),
        }
        spans.append(span(f"{step['kind']} {step['name']}", clock, end, usage, **extra))
        clock = end
    resource = {"attributes": _attributes({"service.name": "answer-recall"})}
    scope = {"scope": {"name": "answer-recall"}, "spans": spans}
    return {"resourceSpans": [{"resource": resource, "scopeSpans": [scope]}]}


def export(trace: Data, model: str) -> bool:
    """True if a collector took it. A broken collector never breaks an answer."""
    endpoint = os.environ.get(ENDPOINT, "")
    if not endpoint.startswith(("http://", "https://")):
        return False
    request = urllib.request.Request(
        endpoint.rstrip("/") + "/v1/traces",
        data=json.dumps(payload(trace, model, time.time_ns())).encode(),
        headers={"content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=3):
            return True
    except (OSError, ValueError) as error:
        log.warning("could not send the trace to the collector: %s", error)
        return False
