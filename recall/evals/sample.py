"""Choose which sections to write cases from: evenly over topic and length, split by page."""

import hashlib
import random
import re
import sqlite3
from dataclasses import dataclass

from recall.corpus import diff
from recall.db import store
from recall.db.store import Section

HELDOUT_PERCENT = 40
SKIP_ANCHORS = re.compile(r"what-s-next|whatsnext|before-you-begin|prerequisites|clean|objectives")


def split_of(path: str) -> str:
    """A page always falls in the same split, so no page serves both."""
    number = int.from_bytes(hashlib.sha256(path.encode()).digest()[:4], "big")
    return "heldout" if number % 100 < HELDOUT_PERCENT else "dev"


def topic(path: str) -> str:
    parts = path.removeprefix("content/en/docs/").split("/")
    return "/".join(parts[:2]) if len(parts) > 2 else parts[0]


def usable(section: Section) -> bool:
    if SKIP_ANCHORS.search(section.anchor) or not 60 <= section.token_count <= 430:
        return False
    # Lists of links have headings and nouns but no facts.
    bullets = sum(1 for line in section.body.splitlines() if line.startswith(("*", "-")))
    return len(section.sentences) >= 3 and bullets <= len(section.sentences) * 0.6


def spread(sections: list[Section], count: int, rng: random.Random) -> list[Section]:
    """Round-robin over topic and length, so large topics do not crowd out small ones."""
    groups: dict[tuple[str, int], list[Section]] = {}
    for section in sections:
        groups.setdefault((topic(section.path), min(section.token_count // 150, 2)), []).append(
            section
        )
    for group in groups.values():
        rng.shuffle(group)
    order = sorted(groups)
    rng.shuffle(order)
    picked: list[Section] = []
    while len(picked) < count and any(groups.values()):
        for key in order:
            if groups[key] and len(picked) < count:
                picked.append(groups[key].pop())
    return picked


@dataclass(frozen=True)
class Plan:
    single_fact: int
    two_sections: int
    version: int
    not_in_docs: int


# About twice the number wanted, because many drafts are rejected.
DRAFTS = {"dev": Plan(104, 44, 28, 36), "heldout": Plan(72, 32, 20, 24)}
SNAPSHOT = {"dev": "S2", "heldout": "S3"}


def question_items(db: sqlite3.Connection, seed: int = 26) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for split, plan in DRAFTS.items():
        snapshot = SNAPSHOT[split]
        rng = random.Random(f"{seed}-{split}")
        pool = [
            s
            for s in store.snapshot_sections(db, snapshot)
            if split_of(s.path) == split and usable(s)
        ]
        used: set[int] = set()

        dated = [s for s in pool if "Feature state:" in s.body]
        groups = {"version": [[s] for s in spread(dated, plan.version, rng)]}
        used |= {g[0].id for g in groups["version"]}
        by_page: dict[str, list[Section]] = {}
        for s in pool:
            if s.id not in used:
                by_page.setdefault(s.path, []).append(s)
        firsts = [rng.choice(g) for _, g in sorted(by_page.items()) if len(g) > 1]
        pairs = []
        for first in spread(firsts, plan.two_sections, rng):
            others = [s for s in by_page[first.path] if s.anchor != first.anchor]
            if others:
                pairs.append([first, rng.choice(others)])
        groups["two_sections"] = pairs
        used |= {x.id for g in pairs for x in g}
        rest = [s for s in pool if s.id not in used]
        groups["single_fact"] = [[s] for s in spread(rest, plan.single_fact, rng)]
        used |= {g[0].id for g in groups["single_fact"]}
        rest = [s for s in pool if s.id not in used]
        groups["not_in_docs"] = [[s] for s in spread(rest, plan.not_in_docs, rng)]
        items += [
            {
                "key": f"{split}-{kind}-{number:03d}",
                "type": kind,
                "split": split,
                "snapshot": snapshot,
                "sections": [s.id for s in group],
            }
            for kind, members in groups.items()
            for number, group in enumerate(members, start=1)
        ]
    return items


FEATURE_STATE = re.compile(r"Feature state:[^\n]*")
NUMBER = re.compile(r"v?\d+(?:\.\d+)*")
# (from, to, split, outdated drafts, unchanged drafts, removed drafts)
PAIR_PLANS = [
    ("S0", "S1", "dev", 34, 30, 6),
    ("S1", "S2", "dev", 34, 30, 6),
    ("S2", "S3", "heldout", 90, 80, 16),
]


def change_kind(old: str, new: str) -> str:
    if FEATURE_STATE.findall(old) != FEATURE_STATE.findall(new):
        return "feature_state"
    if set(NUMBER.findall(old)) - set(NUMBER.findall(new)):
        return "number"
    return "rewrite"


def pair_items(db: sqlite3.Connection, seed: int = 26) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    taken: dict[str, set[tuple[str, str]]] = {"dev": set(), "heldout": set()}
    for old_id, new_id, split, positives, negatives, removals in PAIR_PLANS:
        rng = random.Random(f"{seed}-{old_id}")
        old = diff.section_texts(db, old_id)
        new = diff.section_texts(db, new_id)
        changed: dict[str, list[tuple[diff.Key, diff.Key]]] = {}
        removed: list[diff.Key] = []
        for change in diff.diff(db, old_id, new_id):
            if (
                change.old is None
                or change.old in taken[split]
                or SKIP_ANCHORS.search(change.old[1])
            ):
                continue
            before = old[change.old]
            if not 40 <= len(before.split()) <= 600:
                continue
            if change.new is None:
                removed.append(change.old)
            elif before != new[change.new] and len(new[change.new].split()) <= 700:
                kind = change_kind(before, new[change.new])
                changed.setdefault(kind, []).append((change.old, change.new))
        for group in changed.values():
            rng.shuffle(group)
        rng.shuffle(removed)

        chosen: list[tuple[str, str, diff.Key, diff.Key | None]] = []

        # Outdated drafts favour the changes most likely to move an answer.
        ranked = changed.get("feature_state", []) + changed.get("number", [])
        rng.shuffle(ranked)
        ranked += changed.get("rewrite", [])
        for old_key, new_key in ranked[:positives]:
            chosen.append(("outdated", change_kind(old[old_key], new[new_key]), old_key, new_key))
        used = {c[2] for c in chosen}
        others = [p for group in changed.values() for p in group if p[0] not in used]
        rng.shuffle(others)
        for old_key, new_key in others[:negatives]:
            kind = change_kind(old[old_key], new[new_key])
            chosen.append(("still_valid", kind, old_key, new_key))
        chosen += [("removed", "removed", old_key, None) for old_key in removed[:removals]]
        first = sum(1 for i in items if i["split"] == split) + 1
        for number, (want, kind, old_key, target) in enumerate(chosen, start=first):
            taken[split].add(old_key)
            items.append(
                {
                    "key": f"{split}-pair-{number:03d}",
                    "want": want,
                    "change": kind,
                    "split": split,
                    "from": old_id,
                    "to": new_id,
                    "old": list(old_key),
                    "new": list(target) if target else None,
                }
            )
    return items
