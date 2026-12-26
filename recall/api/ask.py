"""Live answers from the small local model, sent as server-sent events."""

import json
import queue
import threading
from collections.abc import Iterator
from typing import Any

from recall.agent import loop
from recall.agent.config import default_config
from recall.api import schemas as S
from recall.api import views
from recall.db import store
from recall.ledger import otel
from recall.ledger.store import save_answer
from recall.llm.base import LLM
from recall.search.search import Searcher


def describe(step: dict[str, Any], db_path: Any) -> str | None:
    """One line a person can follow, built from what the agent actually did."""
    if step["kind"] != "tool":
        return "Checking the citations" if step["name"] == "citations" else None
    arguments = json.loads(step.get("input") or "{}")
    if step.get("error"):
        return f"{step['name']} was refused or failed"
    if step["name"] == "search_docs":
        return f"Searching for “{arguments.get('query', '')}”"
    if step["name"] == "open_section":
        db = store.connect(db_path)
        section = store.section_by_id(db, int(str(arguments.get("section_id", "0")).strip() or 0))
        db.close()
        return f"Reading {section.title}" if section else "Reading a section"
    return f"Using {step['name']}"


def event(kind: str, data: Any) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream(
    question: str, snapshot: str, llm: LLM, searcher: Searcher, model_role: str = "local"
) -> Iterator[str]:
    events: queue.Queue[str | None] = queue.Queue()
    config = default_config(model_role)

    def work() -> None:
        try:

            def step(entry: dict[str, Any]) -> None:
                if text := describe(entry, searcher.db_path):
                    events.put(event("step", text))

            trace = loop.answer(question, snapshot, llm, searcher, config, on_step=step)
            save_answer(searcher.db, trace, searcher.embedder)
            otel.export(trace, config.settings.model)
            submission = trace["submission"] or {}
            answer = S.SavedAnswer(
                id="live",
                question=question,
                saved_on="",
                model=config.settings.model,
                snapshot=snapshot,
                as_of=store.snapshot_as_of(searcher.db, snapshot),
                outcome=trace["outcome"],
                answer=trace["answer"],
                missing=submission.get("missing", ""),
                claims=views.claims(trace["submission"]),
                searches=trace["tools_tried"].count("search_docs"),
                opened=trace["tools_tried"].count("open_section"),
                seconds=round(trace["latency_ms"] / 1000, 1),
                searched_for=trace["searched"],
            )
            events.put(event("answer", answer.model_dump()))
        except Exception as error:  # the reader must hear about any failure
            events.put(event("failed", f"{type(error).__name__}: {error}"))
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()
    while (item := events.get()) is not None:
        yield item
