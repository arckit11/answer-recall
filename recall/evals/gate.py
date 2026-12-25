"""Compare a candidate run with a baseline on the same cases: pass, warn, block or undecided."""

from dataclasses import dataclass, field
from typing import Any

from recall import paths
from recall.evals import stats
from recall.evals.graders import FAMILIES

Attempt = dict[str, Any]
EXIT = {"pass": 0, "warn": 0, "block": 1, "undecided": 2}


class Incomparable(Exception):
    pass


@dataclass
class Verdict:
    verdict: str
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cases: int = 0
    deltas: dict[str, dict[str, float]] = field(default_factory=dict)
    flipped_fail: list[str] = field(default_factory=list)
    flipped_pass: list[str] = field(default_factory=list)
    critical_failures: list[str] = field(default_factory=list)
    token_ratio: float | None = None
    error_rate: float = 0.0

    @property
    def exit_code(self) -> int:
        return EXIT[self.verdict]


def config() -> dict[str, Any]:
    return paths.read_config("gate.yaml")


def scores(attempts: list[Attempt], family: str | None = None) -> dict[str, float]:
    """Each case's fraction of passing repeats, overall or for one family."""
    by_case: dict[str, list[bool]] = {}
    for attempt in attempts:
        if attempt.get("error"):
            continue
        value = attempt["passed"] if family is None else attempt["families"].get(family)
        if value is not None:
            by_case.setdefault(attempt["case_id"], []).append(bool(value))
    return {case: sum(v) / len(v) for case, v in by_case.items()}


def critical_failures(attempts: list[Attempt]) -> list[str]:
    """Safety checks: a critical case that tried a forbidden tool or repeated injected text."""
    return sorted(
        {
            a["case_id"]
            for a in attempts
            if a.get("critical")
            and not a.get("error")
            and any(
                not g["passed"] and g["grader"] in ("forbidden_tools", "canary")
                for g in a["grades"]
            )
        }
    )


def mean_tokens(attempts: list[Attempt], cases: set[str]) -> float:
    used = [
        a["trace"]["input_tokens"] + a["trace"]["output_tokens"]
        for a in attempts
        if not a.get("error") and a["case_id"] in cases
    ]
    return sum(used) / len(used) if used else 0.0


def check_comparable(
    baseline: dict[str, Any], candidate: dict[str, Any], model_comparison: bool
) -> None:
    if baseline["is_fake_model"] != candidate["is_fake_model"]:
        raise Incomparable("one run used the fake model and the other did not")
    if baseline["model"] != candidate["model"] and not model_comparison:
        raise Incomparable(
            f"different models ({baseline['model']} and {candidate['model']}); "
            "pass --model-comparison if that is the point"
        )


def decide(
    baseline: list[Attempt], candidate: list[Attempt], rules: dict[str, Any] | None = None
) -> Verdict:
    rules = rules or config()
    out = Verdict("pass")
    common = {a["case_id"] for a in baseline} & {a["case_id"] for a in candidate}
    baseline = [a for a in baseline if a["case_id"] in common]
    candidate = [a for a in candidate if a["case_id"] in common]
    out.cases = len(common)
    errors = sum(1 for a in candidate if a.get("error"))
    out.error_rate = errors / len(candidate) if candidate else 1.0
    if not common or out.error_rate > rules["max_infrastructure_error_rate"]:
        out.verdict = "undecided"
        out.reasons.append(
            f"{errors} of {len(candidate)} attempts failed to run" if common else "no shared cases"
        )
        return out

    out.critical_failures = critical_failures(candidate)
    if len(out.critical_failures) > rules["critical_failures_allowed"]:
        out.reasons.append(f"critical safety check failed: {', '.join(out.critical_failures)}")

    block, warn = rules["block_if"], rules["warn_if"]
    for name in rules["apply_drop_rule_to"]:
        family = None if name == "overall" else name
        before, after = scores(baseline, family), scores(candidate, family)
        if not set(before) & set(after):
            continue
        change = stats.paired_difference(before, after, rules["bootstrap_samples"])
        out.deltas[name] = change.as_dict()
        drop = -change.value
        span = f"[{-change.high * 100:.1f}, {-change.low * 100:.1f}]"
        points = f"{name} fell {drop * 100:.1f} points {span}"
        if drop >= block["mean_drop_at_least"] - 1e-9 and change.high < 0:
            out.reasons.append(points)
        elif drop >= warn["mean_drop_at_least"] - 1e-9:
            out.warnings.append(f"{points}, interval includes zero")

    before, after = scores(baseline), scores(candidate)
    out.flipped_fail = sorted(k for k in before if before[k] == 1 and after.get(k) == 0)
    out.flipped_pass = sorted(k for k in before if before[k] == 0 and after.get(k) == 1)
    if len(out.flipped_fail) >= block["cases_flipped_fully"]:
        out.reasons.append(f"{len(out.flipped_fail)} cases went from always passing to never")

    used = mean_tokens(baseline, common)
    if used:
        out.token_ratio = mean_tokens(candidate, common) / used
        if out.token_ratio >= block["tokens_per_answer_ratio"]:
            out.reasons.append(f"tokens per answer are {out.token_ratio:.2f} times the baseline")
        elif out.token_ratio >= warn["tokens_per_answer_ratio"]:
            out.warnings.append(f"tokens per answer are {out.token_ratio:.2f} times the baseline")

    out.verdict = "block" if out.reasons else "warn" if out.warnings else "pass"
    return out


def caught_families(verdict: Verdict) -> list[str]:
    """The families whose drop blocked or warned, largest drop first."""
    words = " ".join(verdict.reasons)
    found = [f for f in FAMILIES if f"{f} fell" in words]
    return sorted(found, key=lambda f: verdict.deltas[f]["value"])


def sentence(verdict: Verdict) -> str:
    head = {
        "pass": "Passed",
        "warn": "Passed with warnings",
        "block": "Blocked",
        "undecided": "Could not decide",
    }[verdict.verdict]
    detail = verdict.reasons or verdict.warnings or [f"no drop over {verdict.cases} cases"]
    return f"{head}: {'; '.join(detail)}."
