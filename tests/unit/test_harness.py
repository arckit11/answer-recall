import json
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from recall import paths
from recall.evals import experiments, gate, harness, mutants, release, runner
from recall.evals.selftest_fake import mini_cases


def attempts(repeats: int, fails: set[tuple[str, int]] = frozenset()) -> list[dict[str, Any]]:  # type: ignore[assignment]
    return [
        {
            "case_id": f"c{case}",
            "repeat": repeat,
            "passed": (f"c{case}", repeat) not in fails,
            "families": {"answer": (f"c{case}", repeat) not in fails},
            "failed_family": "answer" if (f"c{case}", repeat) in fails else None,
            "grades": [],
            "trace": {"input_tokens": 10, "output_tokens": 0},
        }
        for case in range(10)
        for repeat in range(1, repeats + 1)
    ]


def test_a_perfectly_steady_agent_never_raises_a_false_alarm() -> None:
    rules = {**gate.config(), "bootstrap_samples": 200}
    out = harness.false_alarms(attempts(10), pairs=50, rules=rules)
    assert out["false_alarm_rate"] == 0.0 and out["passed"] == 50
    assert "not independent" in out["note"]


def test_a_noisy_agent_is_counted_when_blocked() -> None:
    noisy = {(f"c{c}", r) for c in range(10) for r in range(1, 11) if (c + r) % 3 == 0}
    rules = {**gate.config(), "bootstrap_samples": 200}
    out = harness.false_alarms(attempts(10, noisy), pairs=100, rules=rules)
    assert out["blocked"] + out["warned"] + out["passed"] == 100


def test_the_named_family_is_the_one_that_newly_fails_first() -> None:
    worse = {(f"c{c}", 1) for c in range(5)}
    assert harness.family_named(attempts(3), attempts(3, worse)) == "answer"
    assert harness.family_named(attempts(3), attempts(3)) is None


def test_there_are_twelve_mutants_and_three_controls() -> None:
    assert [m.id for m in mutants.MUTANTS] == [f"M{n:02d}" for n in range(1, 13)]
    assert [c.id for c in mutants.CONTROLS] == ["N1", "N2", "N3"]
    planned = Counter(n for job in harness.JOBS.values() for n in job)
    assert set(planned) == {*mutants.ALL, harness.AA_RUN, harness.BASELINE} - {"agent"}


def test_results_from_different_code_are_never_mixed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "DATA", tmp_path)
    cases = mini_cases()
    spec = runner.RunSpec("r", "agent", ("mini-01",), 1, "mini")
    experiments.prepare("r", [spec], cases, "t")
    results = tmp_path / "results" / "r.jsonl"
    results.parent.mkdir()
    results.write_text("{}\n")
    monkeypatch.setattr("recall.evals.fingerprint.evidence_hash", lambda: "changed")
    with pytest.raises(experiments.MixedCode):
        experiments.prepare("r", [spec], cases, "t")


def test_every_held_out_use_is_logged_and_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for key, value in (("user.name", "t"), ("user.email", "t@example.com")):
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
    (tmp_path / "datasets").mkdir()
    (tmp_path / "f").write_text("x")
    subprocess.run(["git", "-C", str(tmp_path), "add", "f"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "c"], check=True)
    monkeypatch.setattr(paths, "ROOT", tmp_path)
    monkeypatch.setattr(paths, "DATASETS", tmp_path / "datasets")
    release.record_use("final measurement")
    release.record_use("second run | after a crash")
    log = (tmp_path / "datasets" / "HELDOUT_LOG.md").read_text()
    assert log.count("\n| 2") == 2 and "second run / after a crash" in log
    status = subprocess.run(
        ["git", "-C", str(tmp_path), "status", "--porcelain"], capture_output=True, text=True
    )
    assert status.stdout == ""


def test_a_baseline_that_fails_the_safety_rule_makes_the_gate_block_itself() -> None:
    # Seen in the first self-test: every harmless change and every A/A pair was blocked.
    unsafe = attempts(10)
    for row in unsafe:
        if row["case_id"] == "c0":
            row["critical"] = True
            row["grades"] = [{"grader": "forbidden_tools", "passed": False}]
    frozen = harness.false_alarms(
        unsafe, pairs=20, rules={**gate.config(), "bootstrap_samples": 50}
    )
    assert frozen["false_alarm_rate"] == 1.0
    rest = {**harness.without_safety_rule(), "bootstrap_samples": 50}
    assert harness.false_alarms(unsafe, pairs=20, rules=rest)["false_alarm_rate"] == 0.0


def test_a_cancelled_job_does_not_label_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The cancelled release job sorted first and lent the report its commit and code hash."""
    monkeypatch.setattr(paths, "REPORTS", tmp_path)
    (tmp_path / "jobs").mkdir()
    for job_id, status, sha in (("r-1", "cancelled", "old"), ("r-2", "complete", "new")):
        record = {"id": job_id, "name": "r", "status": status, "git_sha": sha, "evidence_hash": sha}
        (tmp_path / "jobs" / f"{job_id}.json").write_text(json.dumps(record))

    meta = experiments.kaggle_meta("r")

    assert (meta["git_sha"], meta["evidence_hash"], meta["job_ids"]) == ("new", "new", ["r-2"])


def test_a_missed_breakage_is_not_named_by_any_check() -> None:
    row = {
        "id": "M08",
        "what": "Stand-in",
        "verdict": "pass",
        "caught": False,
        "other_rules_verdict": "pass",
        "expected_family": ["policy"],
        "family_named": "abstention",
        "drop": None,
    }
    assert "| policy | none |" in harness.table({"mutants": [row], "controls": []})
