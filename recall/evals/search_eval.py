"""Compare keyword, vector, fused and reranked search on questions with known sections (4.4)."""

import json
import math
import sqlite3
import time
from typing import Any

import numpy as np

from recall import paths
from recall.db import store
from recall.evals import fingerprint, stats
from recall.evals.cases import Case
from recall.search.search import MODES, SearchConfig, Searcher

METRICS = ("recall@5", "recall@20", "mrr@10", "ndcg@10")
Key = tuple[str, str]


def metrics(ranked: list[Key], gold: set[Key]) -> dict[str, float]:
    """`ranked` lists sections best first, with the parts of one section already merged."""
    hits = [k in gold for k in ranked]
    first = next((i for i, hit in enumerate(hits[:10], start=1) if hit), None)
    gain = sum(1 / math.log2(i + 1) for i, hit in enumerate(hits[:10], start=1) if hit)
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(gold), 10) + 1))
    return {
        "recall@5": len(set(ranked[:5]) & gold) / len(gold),
        "recall@20": len(set(ranked[:20]) & gold) / len(gold),
        "mrr@10": 1 / first if first else 0.0,
        "ndcg@10": gain / ideal,
    }


def merged(db: sqlite3.Connection, ids: list[int]) -> list[Key]:
    return list(dict.fromkeys((s.path, s.anchor) for s in store.sections_by_ids(db, ids)))


def scorable(cases: list[Case]) -> list[Case]:
    """Questions that have a right section. Hostile ones repeat other questions."""
    return [c for c in cases if c.gold and c.type != "hostile"]


def evaluate(searcher: Searcher, cases: list[Case], say: Any = None) -> dict[str, Any]:
    cases = scorable(cases)
    if not cases:
        raise ValueError("no cases with gold sections")
    config = searcher.config.with_changes(use_rerank=True)
    searcher = searcher.with_config(config)
    searcher.search(cases[0].question, cases[0].snapshot, mode="reranked")  # load the models
    out: dict[str, Any] = {"questions": len(cases), "modes": {}, "per_case": {}}
    for mode in MODES:
        rows: list[dict[str, float]] = []
        latency = []
        for case in cases:
            started = time.perf_counter()
            # Deeper than 20 parts, so that 20 distinct sections can remain after merging.
            ids = searcher.search(case.question, case.snapshot, keep=40, mode=mode)
            latency.append((time.perf_counter() - started) * 1000)
            gold = {(g.path, g.anchor) for g in case.gold}
            rows.append(metrics(merged(searcher.db, ids), gold))
        out["per_case"][mode] = {c.id: r for c, r in zip(cases, rows, strict=True)}
        out["modes"][mode] = {
            **{m: stats.mean_interval([r[m] for r in rows]).as_dict() for m in METRICS},
            "latency_ms": {
                "p50": round(float(np.percentile(latency, 50)), 1),
                "p95": round(float(np.percentile(latency, 95)), 1),
            },
        }
        if say:
            say(f"{mode}: recall@5 {out['modes'][mode]['recall@5']['value']:.3f}")
    out["against_keyword"] = {
        mode: {
            m: stats.paired_difference(
                {k: v[m] for k, v in out["per_case"]["keyword"].items()},
                {k: v[m] for k, v in out["per_case"][mode].items()},
            ).as_dict()
            for m in METRICS
        }
        for mode in MODES[1:]
    }
    out["reranked_against_fused"] = {
        m: stats.paired_difference(
            {k: v[m] for k, v in out["per_case"]["fused"].items()},
            {k: v[m] for k, v in out["per_case"]["reranked"].items()},
        ).as_dict()
        for m in METRICS
    }
    return out


def tune(searcher: Searcher, cases: list[Case]) -> dict[str, Any]:
    """Fused search over a small grid, each setting compared with the current one. Dev only."""
    cases = scorable(cases)
    now = searcher.config

    def run(config: SearchConfig) -> dict[str, dict[str, float]]:
        tried = searcher.with_config(config)
        out = {}
        for case in cases:
            ids = tried.search(case.question, case.snapshot, keep=40, mode="fused")
            gold = {(g.path, g.anchor) for g in case.gold}
            out[case.id] = metrics(merged(tried.db, ids), gold)
        return out

    current = run(now)
    rows = []
    for term_boost in (0.0, 1.0, 2.0):
        for rrf_k in (20, 60, 100):
            result = run(now.with_changes(term_boost=term_boost, rrf_k=rrf_k))
            row: dict[str, Any] = {"term_boost": term_boost, "rrf_k": rrf_k}
            for metric in ("recall@5", "mrr@10"):
                ours = {k: v[metric] for k, v in result.items()}
                row[metric] = round(float(np.mean(list(ours.values()))), 4)
                row[f"{metric} against current"] = stats.paired_difference(
                    {k: v[metric] for k, v in current.items()}, ours
                ).as_dict()
            rows.append(row)
    result_file = {
        "questions": len(cases),
        "dataset_hash": fingerprint.dataset_hash(cases),
        "current": {"term_boost": now.term_boost, "rrf_k": now.rrf_k},
        "tried": rows,
    }
    folder = paths.REPORTS / "search"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "tuning.json").write_text(json.dumps(result_file, indent=1) + "\n")
    return result_file


def write(searcher: Searcher, cases: list[Case], name: str, say: Any = None) -> dict[str, Any]:
    result = evaluate(searcher, cases, say)
    result = {
        "name": name,
        "config": searcher.config.__dict__,
        "dataset_hash": fingerprint.dataset_hash(scorable(cases)),
        "snapshots": sorted({c.snapshot for c in cases}),
        "evidence_hash": fingerprint.evidence_hash(),
        **result,
    }
    folder = paths.REPORTS / "search"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(result, indent=1) + "\n")
    return result
