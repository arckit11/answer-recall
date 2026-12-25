"""Fetch, clean, split, store and embed the snapshots. Running it twice adds nothing."""

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from recall.corpus import clean, fetch, split
from recall.search.embed import Embedder

DOCS = "content/en/"


@dataclass
class Stats:
    pages: int = 0
    sections: int = 0
    words: int = 0
    shortcodes: int = 0
    unknown: dict[str, int] = field(default_factory=dict)


def terms(text: str) -> set[str]:
    """Exact code tokens that word search would break apart."""
    found = set(re.findall(r"(?<![\w-])--[a-zA-Z][\w-]*[a-zA-Z0-9]", text))
    found |= set(re.findall(r"\b[a-zA-Z][\w-]*(?:\.[a-zA-Z][\w-]*)+(?:/[\w.-]+)?", text))
    found |= set(re.findall(r"\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]*)+\b", text))
    found |= set(re.findall(r"\b\w+_\w+\b", text))
    found |= {m for m in re.findall(r"`([^`\s]{2,60})`", text) if re.search(r"[a-zA-Z]", m)}
    return {t.lower().strip(".") for t in found if t.lower() not in ("e.g", "i.e")}


def page_url(path: str) -> str:
    slug = path.removeprefix(DOCS).removesuffix(".md").removesuffix("/_index")
    return f"https://kubernetes.io/{slug}/"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def in_headless_bundle(path: Path) -> bool:
    """Files beside a headless index are fragments for `include`, not pages of their own."""
    index = path.parent / "index.md"
    return index.exists() and bool(clean.front_matter(index.read_text())[0].get("headless"))


def page_files(root: Path, folders: list[str]) -> list[Path]:
    found = (p for f in folders for p in (root / f).rglob("*.md"))
    return sorted((p for p in found if not in_headless_bundle(p)), key=str)


def read_page(path: Path, site: clean.Site) -> tuple[str, str] | None:
    meta, body = clean.front_matter(path.read_text())
    meta["_dir"] = path.parent.relative_to(site.root).as_posix()
    build = meta.get("_build") or meta.get("build") or {}
    if meta.get("headless") or build.get("render") in (False, "never"):
        return None
    title = clean.expand(str(meta.get("title") or path.stem), meta, site).strip()
    return title, clean.expand(body, meta, site)


def ingest_snapshot(
    db: sqlite3.Connection,
    snapshot: dict[str, Any],
    position: int,
    root: Path,
    config: dict[str, Any],
    embedder: Embedder,
) -> Stats:
    site = clean.load_site(root)
    stats = Stats()
    done = db.execute("SELECT 1 FROM snapshot WHERE id = ?", (snapshot["id"],)).fetchone()
    if done:
        return stats
    with db:
        db.execute(
            "INSERT INTO snapshot (id, commit_sha, as_of, position) VALUES (?, ?, ?, ?)",
            (snapshot["id"], snapshot["commit"], snapshot["as_of"], position),
        )
        for file in page_files(root, config["page_folders"]):
            page = read_page(file, site)
            if page is None:
                continue
            title, text = page
            path = file.relative_to(root).as_posix()
            parts = split.split_page(title, text, config["max_part_tokens"], embedder.count)
            if not parts:
                continue
            stats.pages += 1
            stats.sections += len({p.anchor for p in parts})
            for part in parts:
                stats.words += len(part.body.split())
                _store(db, snapshot["id"], path, part, embedder)
    stats.shortcodes = site.seen
    stats.unknown = dict(site.unknown)
    ratio = sum(site.unknown.values()) / max(site.seen, 1)
    if ratio > config["max_unknown_shortcode_ratio"]:
        raise ValueError(f"{snapshot['id']}: {ratio:.1%} unknown shortcodes: {site.unknown}")
    return stats


def _store(
    db: sqlite3.Connection, snapshot: str, path: str, part: split.PagePart, embedder: Embedder
) -> None:
    body = part.body
    embed_text = " > ".join(part.trail) + "\n\n" + body
    digest = sha(embed_text)
    added = db.execute(
        "INSERT OR IGNORE INTO chunk (hash, body_hash, body, embed_text, token_count, sentences) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            digest,
            sha(body),
            body,
            embed_text,
            embedder.count(embed_text),
            json.dumps(part.sentences()),
        ),
    ).rowcount
    if added:
        db.execute("INSERT INTO chunk_words (hash, embed_text) VALUES (?, ?)", (digest, embed_text))
        db.executemany(
            "INSERT OR IGNORE INTO chunk_term (term, hash) VALUES (?, ?)",
            [(term, digest) for term in terms(embed_text)],
        )
    anchor_url = page_url(path) + ("" if part.anchor == "_intro" else f"#{part.anchor}")
    db.execute(
        "INSERT INTO section (snapshot_id, path, anchor, part, heading_trail, url, chunk_hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (snapshot, path, part.anchor, part.part, json.dumps(part.trail), anchor_url, digest),
    )


def embed_missing(db: sqlite3.Connection, embedder: Embedder, batch: int = 256) -> int:
    rows = db.execute("SELECT hash, embed_text FROM chunk WHERE embedding IS NULL").fetchall()
    for start in range(0, len(rows), batch):
        group = rows[start : start + batch]
        vectors = embedder.passages([r["embed_text"] for r in group])
        with db:
            db.executemany(
                "UPDATE chunk SET embedding = ? WHERE hash = ?",
                [
                    (np.asarray(v, dtype=np.float32).tobytes(), r["hash"])
                    for v, r in zip(vectors, group, strict=True)
                ],
            )
    return len(rows)


def ingest(db: sqlite3.Connection, config: dict[str, Any], embedder: Embedder) -> dict[str, Any]:
    report: dict[str, Any] = {"snapshots": {}}
    for position, snapshot in enumerate(config["snapshots"]):
        root = fetch.export(snapshot["commit"], config)
        stats = ingest_snapshot(db, snapshot, position, root, config, embedder)
        report["snapshots"][snapshot["id"]] = stats.__dict__
    report["embedded"] = embed_missing(db, embedder)
    return report
