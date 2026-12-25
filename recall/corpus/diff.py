"""Match sections between two snapshots and say what happened to each (plan 8.1)."""

import difflib
import sqlite3
from dataclasses import dataclass

import numpy as np

MOVED_SIMILARITY = 0.6

Key = tuple[str, str]  # (path, anchor)


@dataclass(frozen=True)
class Change:
    kind: str  # unchanged | moved | edited | removed | added
    old: Key | None
    new: Key | None


def section_texts(db: sqlite3.Connection, snapshot: str) -> dict[Key, str]:
    rows = db.execute(
        "SELECT s.path, s.anchor, c.body FROM section s JOIN chunk c ON c.hash = s.chunk_hash "
        "WHERE s.snapshot_id = ? ORDER BY s.path, s.anchor, s.part",
        (snapshot,),
    )
    out: dict[Key, list[str]] = {}
    for row in rows:
        out.setdefault((row["path"], row["anchor"]), []).append(row["body"])
    return {key: "\n\n".join(parts) for key, parts in out.items()}


def _vectors(db: sqlite3.Connection, snapshot: str, keys: list[Key]) -> np.ndarray:
    rows = []
    for path, anchor in keys:
        blob = db.execute(
            "SELECT c.embedding FROM section s JOIN chunk c ON c.hash = s.chunk_hash "
            "WHERE s.snapshot_id = ? AND s.path = ? AND s.anchor = ? ORDER BY s.part LIMIT 1",
            (snapshot, path, anchor),
        ).fetchone()[0]
        rows.append(np.frombuffer(blob, dtype=np.float32))
    return np.vstack(rows) if rows else np.zeros((0, 384), dtype=np.float32)


def similarity(old: str, new: str) -> float:
    return difflib.SequenceMatcher(None, old.split(), new.split(), autojunk=False).ratio()


def diff(db: sqlite3.Connection, old_snapshot: str, new_snapshot: str) -> list[Change]:
    old, new = section_texts(db, old_snapshot), section_texts(db, new_snapshot)
    changes = [Change("unchanged" if old[k] == new[k] else "edited", k, k) for k in old if k in new]
    gone = [k for k in old if k not in new]
    fresh = [k for k in new if k not in old]
    taken: set[Key] = set()
    by_text: dict[str, list[Key]] = {}
    for key in fresh:
        by_text.setdefault(new[key], []).append(key)
    unmatched: list[Key] = []
    for key in gone:
        twin = next((k for k in by_text.get(old[key], []) if k not in taken), None)
        if twin:
            taken.add(twin)
            changes.append(Change("moved", key, twin))
        else:
            unmatched.append(key)
    # Renamed and rewritten: the nearest vector proposes, the words confirm.
    candidates = [k for k in fresh if k not in taken]
    if unmatched and candidates:
        scores = _vectors(db, old_snapshot, unmatched) @ _vectors(db, new_snapshot, candidates).T
        order = sorted(range(len(unmatched)), key=lambda i: -float(scores[i].max()))
        for i in order:
            key = unmatched[i]
            for j in np.argsort(-scores[i])[:3]:
                match = candidates[int(j)]
                if match not in taken and similarity(old[key], new[match]) >= MOVED_SIMILARITY:
                    taken.add(match)
                    changes.append(Change("moved", key, match))
                    break
    moved = {c.old for c in changes if c.kind == "moved"}
    changes += [Change("removed", k, None) for k in unmatched if k not in moved]
    changes += [Change("added", None, k) for k in fresh if k not in taken]
    return changes
