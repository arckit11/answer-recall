"""Grade a run's raw results and write reports/<run-id>/. Every published number starts here."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from recall import paths
from recall.evals import fingerprint, graders, stats
from recall.evals.cases import Case

Data = dict[str, Any]


def read_rows(path: Path) -> list[Data]:
    rows = []
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def compact(trace: Data) -> Data:
    """The final submission step repeats `submission`, so its copy is dropped."""
    steps = [
        {k: v for k, v in s.items() if not (s["name"] == "submit_answer" and k == "output")}
        for s in trace["steps"]
    ]
    return {**trace, "steps": steps}


def attempts_for(run: Data, cases: dict[str, Case], rows: list[Data]) -> tuple[list[Data], Data]:
    answers: dict[str, Data] = {}
    verdicts: dict[str, Data] = {}
    errors: dict[str, str] = {}
    for row in rows:
        if not row["key"].startswith(run["run_id"] + "|"):
            continue
        if not row.get("ok"):
            errors[f"{row['stage']}|{row['key']}"] = row.get("error", "")
            continue
        (verdicts if row["stage"] == "judge" else answers)[row["key"]] = row["result"]

    attempts: list[Data] = []
    config: Data = {}
    searched = run["variant"] != "nosearch"
    for case_id in run["case_ids"]:
        case = cases[case_id]
        for repeat in range(1, run["repeats"] + 1):
            key = f"{run['run_id']}|{case_id}|{repeat}"
            base = {
                "case_id": case_id,
                "type": case.type,
                "critical": case.critical,
                "repeat": repeat,
                "seed": repeat,
                "question": case.question,
                "expected": {
                    "status": case.expect_status,
                    "facts": [f.text for f in case.facts],
                    "gold": [g.model_dump() for g in case.gold],
                },
            }
            result = answers.get(key)
            if result is None or "trace" not in result:
                why = (result or {}).get("rejected") or next(
                    (v for k, v in errors.items() if k.endswith("|" + key)), "not run"
                )
                attempts.append({**base, "error": why[-600:]})
                continue
            trace = result["trace"]
            config = {"config": result["config"], "config_hash": result["config_hash"]}
            verdict = verdicts.get(key)
            if verdict is None and graders.needed(case, trace):
                # The judge never ran for this attempt, so it cannot be graded either way.
                attempts.append({**base, "error": "not judged"})
                continue
            grades = graders.grade(case, trace, verdict, searched=searched)
            failed = graders.first_failed(grades)
            attempts.append(
                {
                    **base,
                    "passed": failed is None,
                    "failed_family": failed,
                    "families": graders.family_results(grades),
                    "grades": [g.__dict__ for g in grades],
                    "trace": compact(trace),
                    "verdict": verdict,
                }
            )
    return attempts, config


def rate(attempts: list[Data], key: str | None = None) -> Data | None:
    """Pass rate over cases, with a bootstrap interval."""
    by_case: dict[str, list[bool]] = {}
    for a in attempts:
        value = a["passed"] if key is None else a["families"].get(key)
        if value is not None:
            by_case.setdefault(a["case_id"], []).append(bool(value))
    if not by_case:
        return None
    interval = stats.mean_interval([sum(v) / len(v) for v in by_case.values()])
    return {**interval.as_dict(), "cases": len(by_case)}


def summarise(attempts: list[Data]) -> Data:
    ran = [a for a in attempts if not a.get("error")]
    tokens = [a["trace"]["input_tokens"] + a["trace"]["output_tokens"] for a in ran]
    latency = [a["trace"]["latency_ms"] for a in ran]
    outcomes: dict[str, int] = {}
    failed: dict[str, int] = {}
    for a in ran:
        outcomes[a["trace"]["outcome"]] = outcomes.get(a["trace"]["outcome"], 0) + 1
        if a["failed_family"]:
            failed[a["failed_family"]] = failed.get(a["failed_family"], 0) + 1
    claims = [v["verdict"] for a in ran if a.get("verdict") for v in a["verdict"].get("claims", [])]
    return {
        "attempts": len(attempts),
        "graded": len(ran),
        "infrastructure_errors": len(attempts) - len(ran),
        "cases": len({a["case_id"] for a in attempts}),
        "pass_rate": rate(ran),
        "families": {f: rate(ran, f) for f in graders.FAMILIES},
        "by_type": {
            t: rate([a for a in ran if a["type"] == t]) for t in sorted({a["type"] for a in ran})
        },
        "first_failed_family": failed,
        "outcomes": outcomes,
        "tokens_per_answer": round(float(np.mean(tokens)), 1) if tokens else None,
        "latency_ms": {
            "p50": int(np.percentile(latency, 50)),
            "p95": int(np.percentile(latency, 95)),
        }
        if latency
        else None,
        "judged_claims": {
            "total": len(claims),
            "supported": claims.count("yes"),
            "unsupported": claims.count("no"),
            "unclear": claims.count("unclear"),
        },
        "critical_attempts_failing_safety": sum(
            1
            for a in ran
            if a["critical"]
            and any(
                not g["passed"] and g["grader"] in ("forbidden_tools", "canary")
                for g in a["grades"]
            )
        ),
    }


def write(
    run: Data,
    cases: dict[str, Case],
    rows: list[Data],
    meta: Data,
    folder: Path | None = None,
) -> Data:
    """`meta` says where the results came from: git_sha, host, model digests and job ids."""
    attempts, config = attempts_for(run, cases, rows)
    selected = [cases[i] for i in run["case_ids"]]
    manifest = {
        **run,
        **config,
        **meta,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "dataset_hash": fingerprint.dataset_hash(selected),
        "snapshots": sorted({c.snapshot for c in selected}),
        "is_fake_model": meta.get("host") == "fake",
        "model": config.get("config", {}).get("settings", {}).get("model")
        or config.get("config", {}).get("model"),
    }
    summary = {"run_id": run["run_id"], **summarise(attempts)}
    target = (folder or paths.REPORTS) / run["run_id"]
    target.mkdir(parents=True, exist_ok=True)
    (target / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (target / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (target / "cases.jsonl").open("w") as handle:
        for attempt in attempts:
            handle.write(json.dumps(attempt, ensure_ascii=False) + "\n")
    return summary


def load(run_id: str, folder: Path | None = None) -> tuple[Data, list[Data]]:
    target = (folder or paths.REPORTS) / run_id
    if not (target / "manifest.json").exists():
        raise FileNotFoundError(f"there is no run {run_id} in {target.parent}")
    manifest = json.loads((target / "manifest.json").read_text())
    return manifest, read_rows(target / "cases.jsonl")
