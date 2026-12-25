"""Exact cosine scan with sqlite-vec, always inside one snapshot."""

import sqlite3

import numpy as np

from recall.search.embed import Vectors


def search(db: sqlite3.Connection, vector: Vectors, snapshot: str, limit: int) -> list[int]:
    rows = db.execute(
        "SELECT s.id FROM section s JOIN chunk c ON c.hash = s.chunk_hash "
        "WHERE s.snapshot_id = ? ORDER BY vec_distance_cosine(c.embedding, ?), s.id LIMIT ?",
        (snapshot, np.asarray(vector, dtype=np.float32).tobytes(), limit),
    )
    return [r[0] for r in rows]
