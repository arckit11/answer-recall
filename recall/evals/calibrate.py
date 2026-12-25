"""Measure the judge against a person's labels (plan 7.3)."""

import json
import random
from pathlib import Path
from typing import Any

from recall import paths
from recall.evals import report, stats

Data = dict[str, Any]
SAMPLE = 60


def labels_path(root: Path | None = None) -> Path:
    return (root or paths.DATASETS) / "judge_calibration.jsonl"


def load_items(root: Path | None = None) -> list[Data]:
    return report.read_rows(labels_path(root))


def save_items(items: list[Data], root: Path | None = None) -> None:
    path = labels_path(root)
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
    temporary.replace(path)


def judged_claims(run_ids: list[str]) -> list[Data]:
    found: list[Data] = []
    seen: set[str] = set()
    for run_id in run_ids:
        _, attempts = report.load(run_id)
        for attempt in attempts:
            verdict = attempt.get("verdict")
            if attempt.get("error") or not verdict:
                continue
            claims = attempt["trace"]["submission"]["claims"]
            for entry in verdict.get("claims", []):
                if not 1 <= entry["claim"] <= len(claims):
                    continue
                claim = claims[entry["claim"] - 1]
                quotes = [q for c in claim["citations"] for q in c["quotes"]]
                key = claim["text"] + "|" + "|".join(quotes)
                if key in seen:
                    continue
                seen.add(key)
                found.append(
                    {
                        "id": f"{run_id}/{attempt['case_id']}/{attempt['repeat']}/{entry['claim']}",
                        "question": attempt["question"],
                        "claim": claim["text"],
                        "quotes": quotes,
                        "judge": entry["verdict"],
                        "human": None,
                        "by": None,
                        "at": None,
                    }
                )
    return found


def balanced(items: list[Data], size: int = SAMPLE, seed: int = 26) -> list[Data]:
    """As near an equal number of each verdict as there is."""
    rng = random.Random(seed)
    groups: dict[str, list[Data]] = {}
    for item in items:
        groups.setdefault(item["judge"], []).append(item)
    for group in groups.values():
        rng.shuffle(group)
    picked: list[Data] = []
    while len(picked) < size and any(groups.values()):
        for verdict in sorted(groups):
            if groups[verdict] and len(picked) < size:
                picked.append(groups[verdict].pop())
    rng.shuffle(picked)
    return picked


def export(run_ids: list[str], root: Path | None = None) -> int:
    """Labels already given are kept; only the unlabelled places are filled again."""
    kept = [i for i in load_items(root) if i["human"]]
    have = {i["id"] for i in kept}
    fresh = [i for i in judged_claims(run_ids) if i["id"] not in have]
    items = kept + balanced(fresh, max(SAMPLE - len(kept), 0))
    save_items(items, root)
    return len(items)


def measure(items: list[Data]) -> Data:
    labelled = [i for i in items if i["human"]]
    out: Data = {"exported": len(items), "labelled": len(labelled), "calibrated": False}
    if not labelled:
        out["not_measured"] = "no claim has been labelled by a person yet"
        return out
    human = [i["human"] for i in labelled]
    judge = [i["judge"] for i in labelled]
    # "unclear" counts as a failure when grading, so it counts as "no" here too.
    passed_human = [h == "yes" for h in human]
    passed_judge = [j == "yes" for j in judge]
    wrong_pass = sum(j and not h for h, j in zip(passed_human, passed_judge, strict=True))
    wrong_fail = sum(h and not j for h, j in zip(passed_human, passed_judge, strict=True))
    unsupported, supported = passed_human.count(False), passed_human.count(True)
    out.update(
        calibrated=len(labelled) >= min(SAMPLE, len(items)),
        agreement=sum(h == j for h, j in zip(human, judge, strict=True)) / len(labelled),
        kappa=stats.cohen_kappa(human, judge),
        false_pass_rate=wrong_pass / unsupported if unsupported else None,
        false_fail_rate=wrong_fail / supported if supported else None,
    )
    return out


def write_report() -> Data:
    out = measure(load_items())
    folder = paths.REPORTS / "calibration"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps(out, indent=2) + "\n")
    return out
