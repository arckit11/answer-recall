"""Test the harness itself: deliberate breakages, no-change controls and A/A runs (plan 7.5)."""

import json
import random
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from recall import paths
from recall.evals import experiments, fingerprint, gate, mutants, report, runner, stats
from recall.evals.cases import Case, suite

Data = dict[str, Any]

BASELINE = "baseline"
AA_RUN = "aa"
AA_REPEATS = 10
PAIRS = 1000
# The baseline is its own job, so it can be saved before anything is judged against it.
# The rest is two jobs, so two Kaggle sessions can work at once.
JOBS = {
    "harness-base": [BASELINE],
    "harness-a": ["M01", "M02", "M03", "M04", "M05", "M06", "N1", "N2", "N3"],
    "harness-b": ["M07", "M08", "M09", "M10", "M11", "M12", AA_RUN],
}


def specs_for(names: list[str]) -> tuple[list[runner.RunSpec], list[Case]]:
    gate_cases, smoke = suite("gate"), suite("smoke")
    gate_ids, smoke_ids = tuple(c.id for c in gate_cases), tuple(c.id for c in smoke)
    specs = []
    for name in names:
        if name == BASELINE:
            specs.append(runner.RunSpec(BASELINE, "agent", gate_ids, 3, "gate"))
        elif name == AA_RUN:
            specs.append(runner.RunSpec(AA_RUN, "agent", smoke_ids, AA_REPEATS, "smoke"))
        else:
            specs.append(runner.RunSpec(name, name, smoke_ids, 3, "smoke"))
    return specs, gate_cases


def submit(job: str, say: Callable[[str], None] = print) -> Data:
    specs, cases = specs_for(JOBS[job])
    # Named for the code it measures: results from different code are never put together.
    name = f"{job}-{fingerprint.evidence_hash()[:6]}"
    record = experiments.submit(name, specs, cases, f"harness self-test ({job})")
    say(f"submitted {record['id']}")
    return record


def submit_mutants(names: list[str], say: Callable[[str], None] = print) -> None:
    if len(names) > 1:
        for job in JOBS:
            submit(job, say)
        return
    specs, cases = specs_for(names)
    record = experiments.submit(f"selftest-{names[0]}", specs, cases, f"mutant {names[0]}")
    say(f"submitted {record['id']}")


def family_named(baseline: list[Data], candidate: list[Data]) -> str | None:
    """The family that newly failed first most often: what a person reading the report sees."""

    def rates(attempts: list[Data], cases: set[str]) -> dict[str, float]:
        graded = [a for a in attempts if not a.get("error") and a["case_id"] in cases]
        counts = Counter(a["failed_family"] for a in graded if a["failed_family"])
        return {k: v / len(graded) for k, v in counts.items()}

    cases = {a["case_id"] for a in candidate}
    before, after = rates(baseline, cases), rates(candidate, cases)
    rises = {family: after[family] - before.get(family, 0) for family in after}
    best = max(rises, key=lambda f: rises[f], default=None)
    return best if best is not None and rises[best] > 0 else None


def without_safety_rule() -> Data:
    """The frozen rules less the absolute safety one, for reading results afterwards.

    It never decides anything. It says how much of a block came from that single rule.
    """
    return {**gate.config(), "critical_failures_allowed": float("inf")}


def judge_variant(variant: mutants.Variant, baseline: list[Data], folder: Path | None) -> Data:
    manifest, attempts = report.load(variant.id, folder)
    base_manifest, _ = report.load(BASELINE, folder)
    gate.check_comparable(base_manifest, manifest, model_comparison=False)
    verdict = gate.decide(baseline, attempts)
    named = family_named(baseline, attempts)
    other = gate.decide(baseline, attempts, without_safety_rule())
    row: Data = {
        "id": variant.id,
        "what": variant.what,
        "expected_family": list(variant.family),
        "verdict": verdict.verdict,
        "caught": verdict.verdict == "block",
        "other_rules_verdict": other.verdict,
        "family_named": named,
        "family_correct": named in variant.family if variant.family else None,
        "families_that_fell": gate.caught_families(verdict),
        "drop": None,  # positive means worse
        "reasons": verdict.reasons,
        "warnings": verdict.warnings,
        "cases": verdict.cases,
        "infrastructure_error_rate": verdict.error_rate,
        "token_ratio": verdict.token_ratio,
    }
    if drop := verdict.deltas.get("overall"):
        row["drop"] = {"value": -drop["value"], "low": -drop["high"], "high": -drop["low"]}
    return row


def false_alarms(
    attempts: list[Data], pairs: int = PAIRS, seed: int = 26, rules: Data | None = None
) -> Data:
    """Draw 3-against-3 repeats from one agent's repeats. The pairs share data."""
    repeats = sorted({a["repeat"] for a in attempts})
    rng = random.Random(seed)
    tally: Counter[str] = Counter()
    for _ in range(pairs):
        picked = rng.sample(repeats, 6)
        before = [a for a in attempts if a["repeat"] in picked[:3]]
        after = [a for a in attempts if a["repeat"] in picked[3:]]
        tally[gate.decide(before, after, rules).verdict] += 1
    return {
        "pairs": pairs,
        "repeats": len(repeats),
        "blocked": tally["block"],
        "warned": tally["warn"],
        "passed": tally["pass"],
        "undecided": tally["undecided"],
        "false_alarm_rate": tally["block"] / pairs,
        "note": "Pairs are drawn from the same repeats, so they are not independent trials.",
    }


def table(summary: Data) -> str:
    lines = [
        "| Breakage | What it does | Gate | Other rules alone | Should be | Named "
        "| Drop in pass rate (points) |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in summary["mutants"]:
        drop = row["drop"]
        span = (
            f"{drop['value'] * 100:.1f} [{drop['low'] * 100:.1f}, {drop['high'] * 100:.1f}]"
            if drop
            else "not measured"
        )
        verdict = {"block": "blocked", "warn": "missed (warned)", "pass": "missed"}
        lines.append(
            f"| {row['id']} | {row['what']} | {verdict.get(row['verdict'], row['verdict'])} "
            f"| {row['other_rules_verdict']} "
            # A miss was not named by any check, whatever family happened to move most.
            f"| {' or '.join(row['expected_family'])} "
            f"| {(row['family_named'] if row['caught'] else None) or 'none'} | {span} |"
        )
    lines += ["", "| Control | What it changes | Gate | Other rules alone |", "|---|---|---|---|"]
    lines += [
        f"| {r['id']} | {r['what']} | {r['verdict']} | {r['other_rules_verdict']} |"
        for r in summary["controls"]
    ]
    return "\n".join(lines) + "\n"


def summarise(folder: Path | None = None) -> Data:
    """Write reports/selftest/. Anything not run is listed as not measured, never filled in."""
    folder = folder or paths.REPORTS
    _, baseline = report.load(BASELINE, folder)
    out: Data = {"mutants": [], "controls": [], "not_measured": []}
    for group, variants in (("mutants", mutants.MUTANTS), ("controls", mutants.CONTROLS)):
        for variant in variants:
            try:
                out[group].append(judge_variant(variant, baseline, folder))
            except FileNotFoundError:
                out["not_measured"].append(variant.id)
    out["caught"] = sum(r["caught"] for r in out["mutants"])
    out["run"] = len(out["mutants"])
    out["family_correct"] = sum(bool(r["caught"] and r["family_correct"]) for r in out["mutants"])
    out["controls_blocked"] = sum(r["verdict"] == "block" for r in out["controls"])
    out["without_safety_rule"] = {
        "note": "Worked out after seeing the results. The gate is as frozen; this is not it.",
        "caught": sum(r["other_rules_verdict"] == "block" for r in out["mutants"]),
        "controls_blocked": sum(r["other_rules_verdict"] == "block" for r in out["controls"]),
        "false_alarms": None,
    }
    out["baseline_safety_failures"] = gate.critical_failures(baseline)
    try:
        _, repeated = report.load(AA_RUN, folder)
        out["false_alarms"] = false_alarms(repeated)
        out["without_safety_rule"]["false_alarms"] = false_alarms(
            repeated, rules=without_safety_rule()
        )
    except FileNotFoundError:
        out["false_alarms"] = None
        out["not_measured"].append("A/A false-alarm rate")
    manifest, _ = report.load(BASELINE, folder)
    out["baseline"] = {
        "run_id": BASELINE,
        "model": manifest["model"],
        "evidence_hash": manifest.get("evidence_hash"),
        "git_sha": manifest["git_sha"],
        "pass_rate": stats.mean_interval(list(gate.scores(baseline).values())).as_dict(),
    }
    target = folder / "selftest"
    target.mkdir(parents=True, exist_ok=True)
    (target / "summary.json").write_text(json.dumps(out, indent=2) + "\n")
    (target / "TABLE.md").write_text(table(out))
    return out


def save_baseline(reason: str, folder: Path | None = None) -> None:
    """Changing the baseline needs its own commit, with this reason in the file."""
    folder = folder or paths.REPORTS
    report.load(BASELINE, folder)
    data = {"run_id": BASELINE, "reason": reason}
    (folder / "baseline.json").write_text(json.dumps(data, indent=2) + "\n")
