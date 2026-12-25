"""Which saved answers might the new docs have made wrong? (plan 8.1, steps 2 and 3)"""

import sqlite3
from dataclasses import dataclass, field

from recall.corpus import diff
from recall.db import store
from recall.db.store import Section
from recall.search.search import Searcher

Key = tuple[str, str]
NEW_TEXT_DEPTH = 5


@dataclass(frozen=True)
class Quote:
    path: str
    anchor: str
    text: str


@dataclass(frozen=True)
class StoredAnswer:
    id: str
    question: str
    snapshot: str
    answer: str
    quotes: tuple[Quote, ...]


@dataclass
class Candidate:
    triggers: list[str] = field(default_factory=list)
    old: list[Section] = field(default_factory=list)
    new: list[Section] = field(default_factory=list)


@dataclass(frozen=True)
class Changes:
    """What happened to every section between two snapshots, worked out once."""

    by_old: dict[Key, diff.Change]
    fresh: frozenset[Key]  # keys in the new snapshot that are added or edited
    pages: frozenset[str]  # pages with any difference

    @classmethod
    def between(cls, db: sqlite3.Connection, old: str, new: str) -> "Changes":
        changes = diff.diff(db, old, new)
        fresh = {c.new for c in changes if c.kind in ("added", "edited") and c.new}
        pages = {
            key[0]
            for c in changes
            if c.kind != "unchanged"
            for key in (c.old, c.new)
            if key is not None
        }
        by_old = {c.old: c for c in changes if c.old}
        return cls(by_old, frozenset(fresh), frozenset(pages))


def find(
    searcher: Searcher,
    answer: StoredAnswer,
    to_snapshot: str,
    changes: Changes,
    use_new_text: bool = True,
) -> Candidate:
    """An empty candidate means nothing points to a change, so no model is asked."""
    db = searcher.db
    found = Candidate()
    cited: set[Key] = set()
    seen: set[Key] = set()

    def add(sections: list[Section], key: Key, snapshot: str) -> None:
        section = store.whole_section(db, snapshot, *key)
        if section and all(s.id != section.id for s in sections):
            sections.append(section)

    for quote in answer.quotes:
        key = (quote.path, quote.anchor)
        add(found.old, key, answer.snapshot)
        change = changes.by_old.get(key)
        target = change.new if change else None
        if target is None:
            found.triggers.append("quote_missing")
            continue
        cited.add(target)
        section = store.whole_section(db, to_snapshot, *target)
        if section is None or quote.text not in section.body:
            found.triggers.append("quote_missing")
            add(found.new, target, to_snapshot)
        elif change and change.kind == "edited":
            found.triggers.append("section_changed")
            add(found.new, target, to_snapshot)

    if use_new_text:
        ids = searcher.search(answer.question, to_snapshot, keep=NEW_TEXT_DEPTH)
        for section in store.sections_by_ids(db, ids):
            key = (section.path, section.anchor)
            if key in changes.fresh and key not in cited and key not in seen:
                seen.add(key)
                found.triggers.append("new_text")
                add(found.new, key, to_snapshot)
    found.triggers = list(dict.fromkeys(found.triggers))
    # When the cited text is gone, show the judge what search now finds instead.
    if "quote_missing" in found.triggers:
        ids = searcher.search(answer.question, to_snapshot, keep=3)
        for section in store.sections_by_ids(db, ids):
            add(found.new, (section.path, section.anchor), to_snapshot)
    return found
