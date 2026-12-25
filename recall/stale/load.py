"""Put the measured dev results into the ledger, so the Recalls screen shows real output."""

import json
from pathlib import Path
from typing import Any

from recall import paths
from recall.db import store
from recall.ledger.store import add_answer, save_trace
from recall.search.embed import Embedder
from recall.stale import correct

Data = dict[str, Any]


def import_items(db: Any, embedder: Embedder, path: Path | None = None) -> int:
    """Only answers our method flagged become items. Importing twice adds nothing."""
    path = path or paths.REPORTS / "stale" / "dev" / "items.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist: run the dev evaluation first")
    added = 0
    for line in path.read_text().splitlines():
        row = json.loads(line)
        found = row["predictions"]
        ruling = found.get("ours_ruling")
        if not found["ours"] or ruling is None:
            continue
        answer_id = f"measured-{row['id']}"
        if db.execute("SELECT 1 FROM ledger_answer WHERE id = ?", (answer_id,)).fetchone():
            continue
        claims = [
            {"text": row["old_answer"], "citations": [_citation(db, row["from"], q)]}
            for q in row["old_quotes"]
        ]
        with db:
            trace = {
                "question": row["question"],
                "snapshot": row["from"],
                "outcome": "answered",
                "answer": row["old_answer"],
                "input_tokens": 0,
                "output_tokens": 0,
                "seed": 1,
                "latency_ms": 0,
                "steps": [],
            }
            trace_id = save_trace(db, trace)
            add_answer(
                db, trace_id, row["question"], row["from"], claims, embedder, answer_id=answer_id
            )
            correct.add_item(
                db,
                answer_id,
                row["to"],
                found["triggers"],
                ruling.get("verdict", "unsure"),
                ruling.get("reason") or ruling.get("rejected", "The judge gave no usable reply."),
                ruling.get("evidence", []),
                found["draft"],
            )
        added += 1
    return added


def _citation(db: Any, snapshot: str, quote: Data) -> Data:
    parts = store.section_parts(db, snapshot, quote["path"], quote["anchor"])
    part = next((p for p in parts if quote["quote"] in p.body), parts[0])
    return {
        "path": quote["path"],
        "anchor": quote["anchor"],
        "chunk_hash": part.chunk_hash,
        "quotes": [quote["quote"]],
    }
