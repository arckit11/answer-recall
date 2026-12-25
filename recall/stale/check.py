"""`recall stale check`: run detection over the answers saved in the ledger."""

import json
from collections.abc import Callable
from typing import Any

from recall.agent import loop
from recall.agent.config import AgentConfig
from recall.db import store
from recall.llm.base import LLM, Settings
from recall.search.search import Searcher
from recall.stale import correct, judge
from recall.stale.candidates import Changes, Quote, StoredAnswer, find


def saved_answers(searcher: Searcher, snapshot: str) -> list[StoredAnswer]:
    db = searcher.db
    rows = db.execute(
        "SELECT a.id, a.question, a.snapshot_id, t.answer FROM ledger_answer a "
        "JOIN trace t ON t.id = a.trace_id WHERE a.snapshot_id = ? AND a.status = 'current' "
        "ORDER BY a.id",
        (snapshot,),
    ).fetchall()
    answers = []
    for row in rows:
        quotes = db.execute(
            "SELECT path, anchor, quote FROM ledger_quote WHERE answer_id = ? "
            "ORDER BY claim_no, quote",
            (row["id"],),
        )
        answers.append(
            StoredAnswer(
                row["id"],
                row["question"],
                row["snapshot_id"],
                row["answer"],
                tuple(Quote(q["path"], q["anchor"], q["quote"]) for q in quotes),
            )
        )
    return answers


def check(
    searcher: Searcher,
    llm: LLM,
    settings: Settings,
    agent: AgentConfig,
    old: str,
    new: str,
    say: Callable[[str], None] = print,
) -> dict[str, int]:
    """Candidates, then the judge, then a drafted correction for anything not still valid."""
    known = store.snapshot_ids(searcher.db)
    if old not in known or new not in known or known.index(old) >= known.index(new):
        raise ValueError(f"need two snapshots in order, out of {', '.join(known)}")
    changes = Changes.between(searcher.db, old, new)
    tally = {"answers": 0, "candidates": 0, "flagged": 0, "model_calls": 0}
    for answer in saved_answers(searcher, old):
        tally["answers"] += 1
        candidate = find(searcher, answer, new, changes)
        if not candidate.triggers:
            continue
        tally["candidates"] += 1
        ruling = judge.judge(llm, settings, answer, candidate)
        tally["model_calls"] += ruling["usage"]["calls"]
        draft: dict[str, Any] | None = None
        if ruling["verdict"] != "still_valid":
            trace = loop.answer(answer.question, new, llm, searcher, agent)
            tally["model_calls"] += sum(1 for s in trace["steps"] if s["kind"] == "model")
            draft = trace["submission"]
            tally["flagged"] += 1
        with searcher.db:
            correct.add_item(
                searcher.db,
                answer.id,
                new,
                candidate.triggers,
                ruling["verdict"],
                ruling["reason"],
                ruling["evidence"],
                draft,
            )
        say(f"{answer.id}: {ruling['verdict']} ({', '.join(candidate.triggers)})")
    return tally


def as_json(tally: dict[str, int]) -> str:
    return json.dumps(tally, indent=2)
