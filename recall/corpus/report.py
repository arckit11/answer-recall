"""Corpus counts, written to reports/corpus/ so that every quoted number has a source."""

import json
import sqlite3
from typing import Any

from recall import paths
from recall.corpus.diff import diff
from recall.db import store


def counts(db: sqlite3.Connection) -> dict[str, Any]:
    out: dict[str, Any] = {"snapshots": {}, "between": {}}
    for snapshot in store.snapshot_ids(db):
        row = db.execute(
            "SELECT count(DISTINCT s.path) AS pages, "
            "count(DISTINCT s.path || '#' || s.anchor) AS sections, count(*) AS parts "
            "FROM section s WHERE s.snapshot_id = ?",
            (snapshot,),
        ).fetchone()
        words = sum(len(s.body.split()) for s in store.snapshot_sections(db, snapshot))
        out["snapshots"][snapshot] = {**dict(row), "words": words}
    ids = store.snapshot_ids(db)
    for old, new in zip(ids, ids[1:], strict=False):
        tally: dict[str, int] = {}
        for change in diff(db, old, new):
            tally[change.kind] = tally.get(change.kind, 0) + 1
        out["between"][f"{old}-{new}"] = tally
    out["distinct_texts"] = db.execute("SELECT count(*) FROM chunk").fetchone()[0]
    out["distinct_bodies"] = db.execute("SELECT count(DISTINCT body_hash) FROM chunk").fetchone()[0]
    out["largest_embed_tokens"] = db.execute("SELECT max(token_count) FROM chunk").fetchone()[0]
    return out


def write(db: sqlite3.Connection, ingest_result: dict[str, Any]) -> None:
    folder = paths.REPORTS / "corpus"
    folder.mkdir(parents=True, exist_ok=True)
    summary = counts(db)
    target = folder / "summary.json"
    # A second ingest parses nothing, so keep the shortcode counts from the run that did.
    previous = json.loads(target.read_text()) if target.exists() else {}
    shortcodes = previous.get("shortcodes", {})
    for snapshot, stats in ingest_result["snapshots"].items():
        if stats["shortcodes"]:
            shortcodes[snapshot] = {"seen": stats["shortcodes"], "unknown": stats["unknown"]}
    summary["shortcodes"] = shortcodes
    target.write_text(json.dumps(summary, indent=2) + "\n")
