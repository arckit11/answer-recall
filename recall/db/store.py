"""The SQLite file: connection, schema and the section reads that other modules share."""

import hashlib
import json
import sqlite3
from dataclasses import dataclass, replace
from pathlib import Path

import sqlite_vec

from recall import paths

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    target = str(path or paths.db_path())
    if target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(target, check_same_thread=False, timeout=30)
    db.row_factory = sqlite3.Row
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA.read_text())
    return db


@dataclass(frozen=True)
class Section:
    id: int
    snapshot_id: str
    path: str
    anchor: str
    part: int
    heading_trail: list[str]
    url: str
    chunk_hash: str
    body: str
    sentences: list[str]
    token_count: int

    @property
    def title(self) -> str:
        return " > ".join(self.heading_trail)


_SELECT = """
SELECT s.id, s.snapshot_id, s.path, s.anchor, s.part, s.heading_trail, s.url, s.chunk_hash,
       c.body, c.sentences, c.token_count
FROM section s JOIN chunk c ON c.hash = s.chunk_hash
"""


def _section(row: sqlite3.Row) -> Section:
    values = dict(row)
    values["heading_trail"] = json.loads(values["heading_trail"])
    values["sentences"] = json.loads(values["sentences"])
    return Section(**values)


def section_by_id(db: sqlite3.Connection, section_id: int) -> Section | None:
    row = db.execute(_SELECT + "WHERE s.id = ?", (section_id,)).fetchone()
    return _section(row) if row else None


def sections_by_ids(db: sqlite3.Connection, ids: list[int]) -> list[Section]:
    found = {i: section_by_id(db, i) for i in ids}
    return [s for i in ids if (s := found[i]) is not None]


def section_parts(db: sqlite3.Connection, snapshot: str, path: str, anchor: str) -> list[Section]:
    rows = db.execute(
        _SELECT + "WHERE s.snapshot_id = ? AND s.path = ? AND s.anchor = ? ORDER BY s.part",
        (snapshot, path, anchor),
    )
    return [_section(r) for r in rows]


def whole_section(db: sqlite3.Connection, snapshot: str, path: str, anchor: str) -> Section | None:
    """All parts of one section joined, with sentences numbered across them."""
    parts = section_parts(db, snapshot, path, anchor)
    if not parts:
        return None
    return replace(
        parts[0],
        body="\n\n".join(p.body for p in parts),
        sentences=[s for p in parts for s in p.sentences],
    )


def snapshot_sections(db: sqlite3.Connection, snapshot: str) -> list[Section]:
    rows = db.execute(_SELECT + "WHERE s.snapshot_id = ? ORDER BY s.id", (snapshot,))
    return [_section(r) for r in rows]


def layout_hash(db: sqlite3.Connection) -> str:
    """Changes whenever a section row id could point at different text."""
    digest = hashlib.sha256()
    for row in db.execute("SELECT id, chunk_hash FROM section ORDER BY id"):
        digest.update(f"{row[0]}:{row[1]};".encode())
    return digest.hexdigest()[:16]


def snapshot_ids(db: sqlite3.Connection) -> list[str]:
    return [r[0] for r in db.execute("SELECT id FROM snapshot ORDER BY position")]


def snapshot_as_of(db: sqlite3.Connection, snapshot: str) -> str:
    row = db.execute("SELECT as_of FROM snapshot WHERE id = ?", (snapshot,)).fetchone()
    if row is None:
        raise KeyError(f"unknown snapshot {snapshot!r}")
    return str(row[0])
