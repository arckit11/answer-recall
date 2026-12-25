"""The evidence check (plan Part 10).

CI has no GPU, so it cannot run the agent. It hashes everything that affects answers instead, and
if that differs from what the baseline measured, it asks for saved runs of exactly this code and
judges them again itself. It never trusts a stored "pass".

This stops accidents. Someone with write access could still forge a report.
"""

import json
import sys
from pathlib import Path
from typing import Any

from recall import paths
from recall.evals import cases as C
from recall.evals import fingerprint, gate, report

Data = dict[str, Any]


def evidence_runs(reports: Path, current: str, baseline: Data) -> dict[str, list[Data]]:
    """Attempts by case from real, unmodified-settings runs of this code; the newest run wins."""
    manifests = [json.loads(p.read_text()) for p in reports.glob("*/manifest.json")]
    by_case: dict[str, list[Data]] = {}
    for manifest in sorted(manifests, key=lambda m: m["created_at"]):
        if (
            manifest.get("evidence_hash") != current
            or manifest.get("variant") != "agent"
            or manifest.get("overrides")
        ):
            continue
        try:
            gate.check_comparable(baseline, manifest, model_comparison=False)
        except gate.Incomparable:
            continue
        found: dict[str, list[Data]] = {}
        for attempt in report.load(manifest["run_id"], reports)[1]:
            found.setdefault(attempt["case_id"], []).append(attempt)
        by_case.update(found)
    return by_case


def check(reports: Path, datasets: Path, current: str) -> tuple[bool, str]:
    saved = reports / "baseline.json"
    if not saved.exists():
        return True, "no baseline has been saved yet, so there is nothing to compare with"
    base_id = json.loads(saved.read_text())["run_id"]
    manifest, baseline = report.load(base_id, reports)
    if manifest.get("evidence_hash") == current:
        return True, f"the code that answers is what the baseline measured ({current})"
    needed = {c.id for c in C.suite("gate", datasets)}
    by_case = evidence_runs(reports, current, manifest)
    missing = needed - by_case.keys()
    if missing:
        return False, (
            f"what affects answers has changed ({current}), and reports/ lacks a run of it for "
            f"{len(missing)} of the {len(needed)} smoke and critical cases.\n"
            "Run `recall eval run --suite gate`, then `recall job wait`, and commit the report."
        )
    uncovered = needed - {a["case_id"] for a in baseline}
    if uncovered:
        return (
            False,
            f"the baseline does not cover {len(uncovered)} of the smoke and critical cases",
        )
    candidate = [a for case in sorted(needed) for a in by_case[case]]
    verdict = gate.decide([a for a in baseline if a["case_id"] in needed], candidate)
    return verdict.exit_code == 0, gate.sentence(verdict)


def main() -> None:
    ok, message = check(paths.REPORTS, paths.DATASETS, fingerprint.evidence_hash())
    print(f"evidence check {'passed' if ok else 'FAILED'}: {message}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
