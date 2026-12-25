"""FTS5 with BM25, plus a boost for exact code tokens (plan 4.4)."""

import math
import re
import sqlite3

from recall.corpus.ingest import terms

STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i if in is it its my of on or "
    "that the this to what when where which who why will with you your".split()
)


def match_expression(query: str) -> str:
    """Every term quoted, because FTS5 reads characters such as - and . as syntax."""
    words = [w for w in re.findall(r"[\w.\-/]+", query.lower()) if re.search(r"\w", w)]
    kept = [w for w in words if w.strip(".-/") not in STOPWORDS] or words
    return " OR ".join(f'"{w.strip(".")}"' for w in dict.fromkeys(kept))


def search(
    db: sqlite3.Connection, query: str, snapshot: str, limit: int, term_boost: float
) -> list[int]:
    expression = match_expression(query)
    if not expression:
        return []
    rows = db.execute(
        "SELECT s.id, s.chunk_hash, -bm25(chunk_words) AS score FROM chunk_words "
        "JOIN section s ON s.chunk_hash = chunk_words.hash AND s.snapshot_id = ? "
        "WHERE chunk_words MATCH ? ORDER BY score DESC, s.id LIMIT ?",
        (snapshot, expression, limit * 3),
    ).fetchall()
    scores = {r["id"]: float(r["score"]) for r in rows}
    total = db.execute(
        "SELECT count(*) FROM section WHERE snapshot_id = ?", (snapshot,)
    ).fetchone()[0]
    for term in sorted(terms(query)):
        found = db.execute(
            "SELECT s.id FROM chunk_term t JOIN section s ON s.chunk_hash = t.hash "
            "WHERE t.term = ? AND s.snapshot_id = ?",
            (term, snapshot),
        ).fetchall()
        # A rare token says much more than one that is on every page.
        weight = term_boost * math.log(1 + total / (1 + len(found)))
        for row in found:
            scores[row["id"]] = scores.get(row["id"], 0.0) + weight
    return sorted(scores, key=lambda i: (-scores[i], i))[:limit]
