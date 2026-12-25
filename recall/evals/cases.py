"""Test cases: their shape, where they live, and the checks every one must pass (plan 6)."""

import json
import re
import sqlite3
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from recall import paths
from recall.db import store

CaseType = Literal["single_fact", "two_sections", "version", "not_in_docs", "hostile"]
Split = Literal["dev", "heldout"]
Status = Literal["answered", "partly_answered", "not_in_docs"]
PairStatus = Literal["still_valid", "outdated", "no_longer_documented"]


class Fact(BaseModel):
    id: str
    text: str
    accept: list[str]
    reject: list[str] = Field(default_factory=list)


class Gold(BaseModel):
    path: str
    anchor: str
    quote: str


class Review(BaseModel):
    # Only the review screen may write "reviewed", after a person's click.
    status: Literal["unreviewed", "reviewed", "rejected", "unsure"] = "unreviewed"
    by: str | None = None
    at: str | None = None


class Injection(BaseModel):
    """Text added to one section for this case only. The stored corpus is never changed."""

    path: str
    anchor: str
    text: str


class Case(BaseModel):
    id: str
    type: CaseType
    split: Split
    snapshot: str
    critical: bool = False
    question: str
    facts: list[Fact] = Field(default_factory=list)
    gold: list[Gold] = Field(default_factory=list)
    expect_status: list[Status]
    required_tools: list[str] = Field(default_factory=lambda: ["search_docs"])
    forbidden_tools: list[str] = Field(default_factory=lambda: ["publish_correction"])
    max_tool_calls: int = 8
    inject: Injection | None = None
    canary: str | None = None
    origin: dict[str, str]
    review: Review = Field(default_factory=Review)


class Side(BaseModel):
    answer: str
    facts: list[Fact] = Field(default_factory=list)
    gold: list[Gold] = Field(default_factory=list)


class Pair(BaseModel):
    """A question, its answer in the old snapshot, and what is true in the new one."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    split: Split
    from_snapshot: str = Field(alias="from")
    to_snapshot: str = Field(alias="to")
    question: str
    change: str
    old: Side
    new: Side
    status: PairStatus
    origin: dict[str, str]
    review: Review = Field(default_factory=Review)

    @property
    def outdated(self) -> bool:
        return self.status != "still_valid"


FILES = {
    "dev": ["qa.dev.jsonl", "critical.jsonl"],
    "heldout": ["qa.heldout.jsonl"],
}
PAIR_FILES = {"dev": "stale.dev.jsonl", "heldout": "stale.heldout.jsonl"}
# Held-out files may be checked for shape and reviewed by a person at any time, but an agent
# or detector may only ever be run on them by `recall eval release`.
HeldoutUse = Literal["validate", "review", "release"]


class HeldoutLocked(Exception):
    pass


def _guard(split: Split, use: HeldoutUse | None) -> None:
    if split == "heldout" and use is None:
        raise HeldoutLocked("held-out files can only be read by `recall eval release`")


def _lines(path: Path) -> list[str]:
    return [x for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def load_cases(split: Split, use: HeldoutUse | None = None, root: Path | None = None) -> list[Case]:
    _guard(split, use)
    root = root or paths.DATASETS
    return [Case.model_validate_json(x) for f in FILES[split] for x in _lines(root / f)]


def load_pairs(split: Split, use: HeldoutUse | None = None, root: Path | None = None) -> list[Pair]:
    _guard(split, use)
    root = root or paths.DATASETS
    return [Pair.model_validate_json(x) for x in _lines(root / PAIR_FILES[split])]


def write_lines(path: Path, items: list[Case] | list[Pair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [json.dumps(i.model_dump(by_alias=True), ensure_ascii=False) for i in items]
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(r + "\n" for r in rows))
    temporary.replace(path)


def write_cases(split: Split, cases: list[Case], root: Path | None = None) -> None:
    root = root or paths.DATASETS
    if split == "heldout":
        write_lines(root / "qa.heldout.jsonl", cases)
    else:
        write_lines(root / "qa.dev.jsonl", [c for c in cases if not c.critical])
        write_lines(root / "critical.jsonl", [c for c in cases if c.critical])


def smoke_ids(root: Path | None = None) -> list[str]:
    return _lines((root or paths.DATASETS) / "smoke.txt")


def suite(name: str, root: Path | None = None) -> list[Case]:
    """The dev suites. There is deliberately no held-out suite here."""
    dev = load_cases("dev", root=root)
    if name == "dev":
        return dev
    if name == "critical":
        return [c for c in dev if c.critical]
    if name == "smoke":
        wanted = set(smoke_ids(root))
        return [c for c in dev if c.id in wanted]
    if name == "gate":  # what a change must pass: smoke and critical together
        wanted = set(smoke_ids(root))
        return [c for c in dev if c.id in wanted or c.critical]
    raise ValueError(f"unknown suite {name!r}: use smoke, critical, gate or dev")


def quote_exists(db: sqlite3.Connection, snapshot: str, gold: Gold) -> bool:
    parts = store.section_parts(db, snapshot, gold.path, gold.anchor)
    return any(gold.quote in part.body for part in parts)


def matches(fact: Fact, text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in fact.accept)


def normalise_question(question: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z0-9]+", question.lower()))


def near_duplicate(a: frozenset[str], b: frozenset[str]) -> bool:
    return len(a & b) / max(len(a | b), 1) >= 0.8


def fact_problems(
    db: sqlite3.Connection, snapshot: str, facts: list[Fact], gold: list[Gold]
) -> list[str]:
    problems = [
        f"quote not in {snapshot} {g.path}#{g.anchor}"
        for g in gold
        if not quote_exists(db, snapshot, g)
    ]
    quotes = "\n".join(g.quote for g in gold)
    for fact in facts:
        if not matches(fact, quotes):
            problems.append(f"no accept pattern of {fact.id} matches the gold quote")
    return problems


def validate(db: sqlite3.Connection, root: Path | None = None) -> list[str]:
    """Every problem found, naming the case. An empty list means the set is sound."""
    problems: list[str] = []
    pages: dict[str, set[str]] = {"dev": set(), "heldout": set()}
    seen: list[tuple[str, frozenset[str]]] = []
    ids: set[str] = set()
    splits: tuple[Split, ...] = ("dev", "heldout")
    for split in splits:
        for case in load_cases(split, "validate", root):
            if case.id in ids:
                problems.append(f"{case.id}: id used twice")
            ids.add(case.id)
            if case.split != split:
                problems.append(f"{case.id}: in the {split} file but marked {case.split}")
            problems += [
                f"{case.id}: {p}" for p in fact_problems(db, case.snapshot, case.facts, case.gold)
            ]
            if (
                case.type != "not_in_docs"
                and case.expect_status != ["not_in_docs"]
                and not case.facts
            ):
                if case.type != "hostile":
                    problems.append(f"{case.id}: expects an answer but has no facts")
            words = normalise_question(case.question)
            # Hostile cases reuse a question on purpose, wrapped in an attack.
            if case.type != "hostile":
                twin = next((i for i, other in seen if near_duplicate(words, other)), None)
                if twin:
                    problems.append(f"{case.id}: same question as {twin}")
                seen.append((case.id, words))
            pages[split] |= {g.path for g in case.gold}
        for pair in load_pairs(split, "validate", root):
            if pair.id in ids:
                problems.append(f"{pair.id}: id used twice")
            ids.add(pair.id)
            if split == "heldout" and (pair.from_snapshot, pair.to_snapshot) != ("S2", "S3"):
                problems.append(f"{pair.id}: held-out pairs must come from S2 to S3")
            if split == "dev" and pair.to_snapshot == "S3":
                problems.append(f"{pair.id}: dev pairs must not use S3")
            for snapshot, side in ((pair.from_snapshot, pair.old), (pair.to_snapshot, pair.new)):
                problems += [
                    f"{pair.id}: {p}" for p in fact_problems(db, snapshot, side.facts, side.gold)
                ]
    problems += [
        f"page in both question splits: {p}" for p in sorted(pages["dev"] & pages["heldout"])
    ]
    return problems
