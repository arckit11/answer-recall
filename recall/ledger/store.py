"""The answer ledger: every saved answer with its claims, quotes and where they came from."""

import sqlite3
import uuid
from typing import Any

import numpy as np

from recall.search.embed import Embedder

Trace = dict[str, Any]


def save_trace(db: sqlite3.Connection, trace: Trace, run_id: str | None = None) -> str:
    trace_id = uuid.uuid4().hex[:16]
    db.execute(
        "INSERT INTO trace (id, run_id, question, snapshot_id, outcome, answer, input_tokens, "
        "output_tokens, seed, latency_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            trace_id,
            run_id,
            trace["question"],
            trace["snapshot"],
            trace["outcome"],
            trace["answer"],
            trace["input_tokens"],
            trace["output_tokens"],
            trace["seed"],
            trace["latency_ms"],
        ),
    )
    db.executemany(
        "INSERT INTO step (trace_id, n, kind, name, input, output, error, latency_ms, "
        "input_tokens, output_tokens) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                trace_id,
                s["n"],
                s["kind"],
                s["name"],
                s.get("input"),
                s.get("output"),
                s.get("error"),
                s["latency_ms"],
                s.get("input_tokens"),
                s.get("output_tokens"),
            )
            for s in trace["steps"]
        ],
    )
    return trace_id


def add_answer(
    db: sqlite3.Connection,
    trace_id: str,
    question: str,
    snapshot: str,
    claims: list[dict[str, Any]],
    embedder: Embedder,
    supersedes: str | None = None,
    answer_id: str | None = None,
) -> str:
    answer_id = answer_id or uuid.uuid4().hex[:16]
    vector = np.asarray(embedder.query(question), dtype=np.float32).tobytes()
    db.execute(
        "INSERT INTO ledger_answer (id, trace_id, question, question_embedding, snapshot_id, "
        "supersedes) VALUES (?, ?, ?, ?, ?, ?)",
        (answer_id, trace_id, question, vector, snapshot, supersedes),
    )
    for number, claim in enumerate(claims, start=1):
        for citation in claim["citations"]:
            for quote in citation["quotes"]:
                db.execute(
                    "INSERT OR IGNORE INTO ledger_quote (answer_id, claim_no, path, anchor, "
                    "chunk_hash, quote) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        answer_id,
                        number,
                        citation["path"],
                        citation["anchor"],
                        citation["chunk_hash"],
                        quote,
                    ),
                )
    return answer_id


def save_answer(db: sqlite3.Connection, trace: Trace, embedder: Embedder) -> str | None:
    """Save the trace, and put the answer in the ledger if it has cited claims."""
    with db:
        trace_id = save_trace(db, trace)
        final = trace["submission"]
        if not final or not final["claims"]:
            return None
        return add_answer(
            db, trace_id, trace["question"], trace["snapshot"], final["claims"], embedder
        )


def answer_text(db: sqlite3.Connection, answer_id: str) -> str:
    row = db.execute(
        "SELECT t.answer FROM ledger_answer a JOIN trace t ON t.id = a.trace_id WHERE a.id = ?",
        (answer_id,),
    ).fetchone()
    return str(row[0]) if row else ""
