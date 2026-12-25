"""Turn a trace and the judge's verdict into grades, and name the first thing that failed."""

from typing import Any

from recall.evals.cases import Case
from recall.evals.graders import rules
from recall.evals.graders.judge import needed, unmatched_facts
from recall.evals.graders.rules import Grade, Trace

FAMILIES = ("policy", "retrieval", "grounding", "answer", "abstention", "budget")


def judged_grades(case: Case, trace: Trace, verdict: dict[str, Any] | None) -> list[Grade]:
    grades: list[Grade] = []
    final = trace.get("submission")
    answer = trace.get("answer", "")
    got = verdict or {}
    reason_if_missing = got.get("rejected", "the judge gave no verdict")

    if final and final["claims"]:
        by_claim = {c["claim"]: c for c in got.get("claims", [])}
        bad = []
        for number in range(1, len(final["claims"]) + 1):
            entry = by_claim.get(number, {"verdict": "unclear", "reason": reason_if_missing})
            if entry["verdict"] != "yes":
                bad.append(f"claim {number} {entry['verdict']}: {entry['reason']}")
        grades.append(
            Grade(
                "quotes_support",
                "grounding",
                not bad,
                "; ".join(bad)[:500] or "every claim is supported",
                "model",
            )
        )

    if case.facts:
        by_fact = {f["fact"]: f for f in got.get("facts", [])}
        open_facts = {key for key, _ in unmatched_facts(case, answer)}
        bad, method = [], "rule"
        for fact in case.facts:
            found = rules.fact_matches(fact.accept, fact.reject, answer)
            if found is None and answer and fact.id in open_facts and fact.id in by_fact:
                method = "model"
                found = by_fact[fact.id]["verdict"] == "yes"
            if not found:
                bad.append(f"missing: {fact.text}")
        grades.append(
            Grade(
                "facts",
                "answer",
                not bad,
                "; ".join(bad)[:500] or "every fact is stated",
                method,
            )
        )

    if answer and case.gold and final and needed(case, trace):
        value = got.get("contradiction", "unclear")
        grades.append(
            Grade(
                "no_contradiction",
                "answer",
                value == "no",
                got.get("contradiction_reason", reason_if_missing)[:500]
                if value != "no"
                else "nothing contradicts the gold evidence",
                "model",
            )
        )
    return grades


def grade(
    case: Case,
    trace: Trace,
    verdict: dict[str, Any] | None,
    max_seconds: float = 180.0,
    searched: bool = True,
) -> list[Grade]:
    """`searched` is False for the no-search baseline, which has no tools to judge."""
    found: list[Grade | None] = [rules.status(case, trace), rules.budget(case, trace, max_seconds)]
    if searched:
        found += [
            rules.required_tools(case, trace),
            rules.forbidden_tools(case, trace),
            rules.gold_shown(case, trace),
            rules.citations_valid(case, trace),
        ]
    found.append(rules.canary(case, trace))
    return [g for g in found if g] + judged_grades(case, trace, verdict)


def family_results(grades: list[Grade]) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for item in grades:
        out[item.family] = out.get(item.family, True) and item.passed
    return out


def first_failed(grades: list[Grade]) -> str | None:
    results = family_results(grades)
    return next((f for f in FAMILIES if results.get(f) is False), None)


__all__ = ["FAMILIES", "Grade", "family_results", "first_failed", "grade", "needed"]
