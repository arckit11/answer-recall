"""Only a person's approval replaces an answer, and the old one is kept (plan 8.1, step 5)."""

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

from recall.ledger.store import add_answer
from recall.search.embed import Embedder


class AlreadyDecided(Exception):
    pass


def add_item(
    db: sqlite3.Connection,
    answer_id: str,
    to_snapshot: str,
    triggers: list[str],
    verdict: str,
    reason: str,
    evidence: list[dict[str, Any]],
    draft: dict[str, Any] | None,
) -> bool:
    """One item per answer and snapshot, so checking twice changes nothing."""
    added = db.execute(
        "INSERT OR IGNORE INTO recall_item (answer_id, to_snapshot, trigger, verdict, reason, "
        "evidence, draft) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            answer_id,
            to_snapshot,
            ",".join(triggers),
            verdict,
            reason,
            json.dumps(evidence),
            json.dumps(draft) if draft else None,
        ),
    ).rowcount
    if added and verdict != "still_valid":
        db.execute("UPDATE ledger_answer SET status = 'flagged' WHERE id = ?", (answer_id,))
    return bool(added)


def decide(db: sqlite3.Connection, item_id: int, decision: str, embedder: Embedder) -> str | None:
    """`approved` publishes the draft as a new answer. Returns the new answer's id."""
    if decision not in ("approved", "dismissed"):
        raise ValueError("decision must be approved or dismissed")
    with db:
        item = db.execute("SELECT * FROM recall_item WHERE id = ?", (item_id,)).fetchone()
        if item is None:
            raise KeyError(f"no recall item {item_id}")
        if item["decision"]:
            raise AlreadyDecided(f"item {item_id} was already {item['decision']}")
        old = db.execute(
            "SELECT * FROM ledger_answer WHERE id = ?", (item["answer_id"],)
        ).fetchone()
        new_id = None
        if decision == "approved":
            draft = json.loads(item["draft"]) if item["draft"] else None
            if not draft:
                raise ValueError("there is no drafted correction to approve")
            new_id = add_answer(
                db,
                old["trace_id"],
                old["question"],
                item["to_snapshot"],
                draft["claims"],
                embedder,
                supersedes=old["id"],
                answer_id=f"{old['id']}-{item['to_snapshot']}",
            )
            # A draft that found nothing withdraws the answer rather than replacing its claims.
            status = "corrected" if draft["claims"] else "withdrawn"
        else:
            status = "current"
        db.execute("UPDATE ledger_answer SET status = ? WHERE id = ?", (status, old["id"]))
        db.execute(
            "UPDATE recall_item SET decision = ?, decided_at = ? WHERE id = ?",
            (decision, datetime.now(UTC).isoformat(timespec="seconds"), item_id),
        )
    return new_id
