"""Run our method and the three baselines on labelled pairs, and measure them (plan 8.2)."""

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from recall import paths
from recall.evals import runner, stats
from recall.evals.cases import Case, Pair
from recall.jobs.work import Context, Data, Handler, Item
from recall.llm.base import LLM, Settings
from recall.llm.structured import ask
from recall.stale import baselines, judge
from recall.stale.candidates import Candidate, Changes, Quote, StoredAnswer, find

METHODS = ("ours", "ours_without_new_text", "B1_page_changed", "B2_section_changed", "B3_ask_again")


def stored(pair: Pair) -> StoredAnswer:
    """The answer as it was saved: the drafted old answer and the sentences it quoted."""
    quotes = tuple(Quote(g.path, g.anchor, g.quote) for g in pair.old.gold)
    return StoredAnswer(pair.id, pair.question, pair.from_snapshot, pair.old.answer, quotes)


def as_case(pair: Pair) -> Case:
    """The question asked again on the new snapshot, for B3 and for the correction draft."""
    return Case(
        id=pair.id,
        type="single_fact",
        split=pair.split,
        snapshot=pair.to_snapshot,
        question=pair.question,
        expect_status=["answered", "partly_answered", "not_in_docs"],
        origin=pair.origin,
    )


def build_job(run_id: str, pairs: list[Pair]) -> Data:
    cases = [as_case(p) for p in pairs]
    spec = runner.RunSpec(run_id, "agent", tuple(c.id for c in cases), 1, "stale")
    answers = runner.items_for(spec, {c.id: c for c in cases})
    return {
        "purpose": f"outdated-answer pairs ({run_id})",
        "stages": [
            {
                "name": "stale_answer",
                "role": "answer",
                "handler": "answer",
                "items": answers,
                "calls_per_item": runner.CALLS_PER_ANSWER,
            },
            {
                "name": "stale_judge",
                "role": "recall",
                "handler": "stale_judge",
                "after": "stale_answer",
                "run_id": run_id,
                "pairs": [p.model_dump(by_alias=True) for p in pairs],
                "expected_items": int(len(pairs) * 2.2),
            },
        ],
    }


class Changed:
    """One diff per pair of snapshots, shared by every item."""

    def __init__(self) -> None:
        self.cache: dict[tuple[str, str], Changes] = {}

    def __call__(self, context: Context, old: str, new: str) -> Changes:
        if (old, new) not in self.cache:
            self.cache[(old, new)] = Changes.between(context.db, old, new)
        return self.cache[(old, new)]


CHANGES = Changed()


def candidate_for(context: Context, pair: Pair, use_new_text: bool) -> Candidate:
    changes = CHANGES(context, pair.from_snapshot, pair.to_snapshot)
    return find(context.searcher, stored(pair), pair.to_snapshot, changes, use_new_text)


def same_evidence(a: Candidate, b: Candidate) -> bool:
    return [s.id for s in a.new] == [s.id for s in b.new]


def plan_stale(context: Context, stage: Data) -> list[Item]:
    items: list[Item] = []
    answers = context.results.get(stage["after"], {})
    for raw in stage["pairs"]:
        pair = Pair.model_validate(raw)
        full = candidate_for(context, pair, True)
        plain = candidate_for(context, pair, False)
        if full.triggers:
            items.append(Item(f"{pair.id}|ours", {"kind": "ours", "pair": raw, "new_text": True}))
        if plain.triggers and not (full.triggers and same_evidence(full, plain)):
            data = {"kind": "ours", "pair": raw, "new_text": False}
            items.append(Item(f"{pair.id}|plain", data))
        answer = answers.get(f"{stage['run_id']}|{pair.id}|1")
        if answer and "trace" in answer:
            trace = answer["trace"]
            # No answer this time is a difference in itself and needs no model to see.
            if trace["outcome"] in ("answered", "partly_answered"):
                data = {"kind": "compare", "pair": raw, "new_answer": trace["answer"]}
                items.append(Item(f"{pair.id}|compare", data))
    return items


class Same(BaseModel):
    same: bool
    reason: str


def compare(llm: LLM, settings: Settings, question: str, before: str, after: str) -> Data:
    prompt = (
        f"QUESTION: {question}\nEARLIER ANSWER: {before}\nNEW ANSWER: {after}\n\n"
        "same: do the two answers tell the user the same thing? Extra detail or other wording is "
        "fine. A different value, default, version, stage, name or step is not. reason: one "
        "sentence."
    )
    result, usage = ask(llm, settings, judge.SYSTEM, prompt, Same)
    return {**result.model_dump(), "usage": usage}


def run_stale(context: Context, item: Item, llm: LLM, settings: Settings) -> Data:
    pair = Pair.model_validate(item.data["pair"])
    if item.data["kind"] == "compare":
        return compare(llm, settings, pair.question, pair.old.answer, item.data["new_answer"])
    candidate = candidate_for(context, pair, item.data["new_text"])
    ruling = judge.judge(llm, settings, stored(pair), candidate)
    return {**ruling, "triggers": candidate.triggers}


HANDLERS = {"stale_judge": Handler(plan_stale, run_stale)}


# ---- measuring ---------------------------------------------------------------


def predictions(context: Context, pair: Pair, run_id: str, results: dict[str, Data]) -> Data | None:
    """Each method's flag for one pair, or None if a needed result is missing."""
    answer = results.get("stale_answer", {}).get(f"{run_id}|{pair.id}|1")
    judged = results.get("stale_judge", {})
    if not answer or "trace" not in answer:
        return None
    changes = CHANGES(context, pair.from_snapshot, pair.to_snapshot)
    full = candidate_for(context, pair, True)
    plain = candidate_for(context, pair, False)
    out: Data = {
        "triggers": full.triggers,
        "B1_page_changed": baselines.b1_page_changed(stored(pair), changes),
        "B2_section_changed": baselines.b2_section_changed(stored(pair), changes),
    }
    for name, candidate, key in (
        ("ours", full, f"{pair.id}|ours"),
        (
            "ours_without_new_text",
            plain,
            f"{pair.id}|ours" if same_evidence(full, plain) else f"{pair.id}|plain",
        ),
    ):
        if not candidate.triggers:
            out[name], out[f"{name}_ruling"] = False, None
            continue
        ruling = judged.get(key)
        if ruling is None:
            return None
        # A judge that could not answer leaves the answer in front of a person.
        out[name] = ruling.get("verdict", "unsure") != "still_valid"
        out[f"{name}_ruling"] = ruling
    trace = answer["trace"]
    out["new_answer"] = trace["answer"]
    out["new_outcome"] = trace["outcome"]
    out["draft"] = trace["submission"]
    out["answer_tokens"] = trace["input_tokens"] + trace["output_tokens"]
    out["answer_calls"] = sum(1 for s in trace["steps"] if s["kind"] == "model")
    if trace["outcome"] in ("answered", "partly_answered"):
        same = judged.get(f"{pair.id}|compare")
        if same is None:
            return None
        out["B3_ask_again"] = not same.get("same", False)
        out["compare"] = same
    else:
        out["B3_ask_again"] = True
        out["compare"] = None
    return out


def _tokens(ruling: Data | None) -> int:
    usage = (ruling or {}).get("usage", {})
    return int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))


def costs(rows: list[Data], method: str, per_call_hours: Data) -> Data:
    """Model calls, tokens and GPU hours per 1,000 saved answers."""
    calls = tokens = hours = 0.0
    for row in rows:
        p = row["predictions"]
        if method.startswith("ours"):
            ruling = p[f"{method}_ruling"]
            used = ruling["usage"]["calls"] if ruling and "usage" in ruling else 0
            calls += used
            tokens += _tokens(ruling)
            hours += used * per_call_hours.get("judge", 0.0)
        elif method == "B3_ask_again":
            compared = p["compare"]
            calls += p["answer_calls"] + (1 if compared else 0)
            tokens += p["answer_tokens"] + _tokens(compared)
            hours += per_call_hours.get("answer", 0.0)
            hours += per_call_hours.get("judge", 0.0) if compared else 0.0
    scale = 1000 / max(len(rows), 1)
    measured = bool(per_call_hours) or not (method.startswith("ours") or method.startswith("B3"))
    return {
        "model_calls": round(calls * scale, 1),
        "tokens": round(tokens * scale),
        "gpu_hours": round(hours * scale, 3) if measured else None,
    }


def measure(rows: list[Data], per_call_hours: Data) -> Data:
    truth = [r["status"] != "still_valid" for r in rows]
    methods = {}
    for name in METHODS:
        flags = [bool(r["predictions"][name]) for r in rows]
        methods[name] = {
            **stats.prf_intervals(truth, flags),
            "flagged": sum(flags),
            "per_1000_answers": costs(rows, name, per_call_hours),
        }
    paired = {}
    for other in METHODS[1:]:
        paired[other] = f1_difference(
            truth,
            [bool(r["predictions"]["ours"]) for r in rows],
            [bool(r["predictions"][other]) for r in rows],
        )
    return {
        "pairs": len(rows),
        "truly_outdated": sum(truth),
        "methods": methods,
        "ours_f1_minus": paired,
    }


def f1_difference(
    truth: list[bool], ours: list[bool], other: list[bool], samples: int = 10_000
) -> dict[str, float] | None:
    """Both methods scored on the same resampled pairs."""
    import numpy as np

    def f1(t: Any, f: Any) -> Any:
        hit = (t & f).sum(axis=-1)
        total = t.sum(axis=-1) + f.sum(axis=-1)
        return np.where(total > 0, 2 * hit / np.maximum(total, 1), 0.0)

    t, a, b = (np.asarray(x, dtype=bool) for x in (truth, ours, other))
    if not len(t):
        return None
    rows = np.random.default_rng(stats.SEED).integers(0, len(t), size=(samples, len(t)))
    draws = f1(t[rows], a[rows]) - f1(t[rows], b[rows])
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"value": float(f1(t, a) - f1(t, b)), "low": float(low), "high": float(high)}


def report(
    context: Context,
    split: str,
    run_id: str,
    pairs: list[Pair],
    results: dict[str, Data],
    meta: Data,
    folder: Path | None = None,
) -> Data:
    """`meta.per_call_hours` carries measured GPU hours per answer and per judge call."""
    rows, missing = [], []
    for pair in pairs:
        found = predictions(context, pair, run_id, results)
        if found is None:
            missing.append(pair.id)
            continue
        rows.append(
            {
                "id": pair.id,
                "status": pair.status,
                "change": pair.change,
                "question": pair.question,
                "from": pair.from_snapshot,
                "to": pair.to_snapshot,
                "old_answer": pair.old.answer,
                "old_quotes": [g.model_dump() for g in pair.old.gold],
                "true_new_answer": pair.new.answer,
                "predictions": found,
            }
        )
    if not rows:
        raise ValueError("no pair has a complete set of results")
    summary = {
        "split": split,
        "run_id": run_id,
        "not_run": missing,
        "dataset_hash": hashlib.sha256(
            json.dumps([p.model_dump(by_alias=True, exclude={"review"}) for p in pairs]).encode()
        ).hexdigest()[:16],
        **meta,
        **measure(rows, meta.get("per_call_hours", {})),
    }
    target = (folder or paths.REPORTS / "stale") / split
    target.mkdir(parents=True, exist_ok=True)
    (target / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (target / "items.jsonl").open("w") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return summary
