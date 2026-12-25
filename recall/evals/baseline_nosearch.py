"""With search against without it, on the same cases.

A no-search answer has no sections or citations to judge, so both sides are scored on the same
thing: the right status and every expected fact (the answer and abstention checks).
"""

import json
from pathlib import Path
from typing import Any

from recall import paths
from recall.evals import report, stats

Data = dict[str, Any]
FAMILIES = ("answer", "abstention")


def correct(attempts: list[Data]) -> dict[str, float]:
    """Each case's share of repeats with a right answer."""
    by_case: dict[str, list[bool]] = {}
    for attempt in attempts:
        if not attempt.get("error"):
            right = all(attempt["families"].get(f, True) for f in FAMILIES)
            by_case.setdefault(attempt["case_id"], []).append(right)
    return {case: sum(v) / len(v) for case, v in by_case.items()}


def compare(agent: list[Data], plain: list[Data]) -> Data:
    ours, theirs = correct(agent), correct(plain)
    shared = sorted(ours.keys() & theirs.keys())
    return {
        "measure": "right status and every expected fact",
        "cases": len(shared),
        "agent_correct": stats.mean_interval([ours[c] for c in shared]).as_dict(),
        "no_search_correct": stats.mean_interval([theirs[c] for c in shared]).as_dict(),
        "difference": stats.paired_difference(theirs, ours).as_dict(),
    }


def write(agent_run: str, plain_run: str, split: str, folder: Path | None = None) -> Data:
    folder = folder or paths.REPORTS
    out = compare(report.load(agent_run, folder)[1], report.load(plain_run, folder)[1])
    out.update(agent_run=agent_run, no_search_run=plain_run)
    target = folder / split
    target.mkdir(parents=True, exist_ok=True)
    (target / "comparison.json").write_text(json.dumps(out, indent=2) + "\n")
    return out
