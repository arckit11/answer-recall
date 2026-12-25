from typing import Any

import pytest

from recall.evals import gate

RULES = gate.config()


def attempts(
    passing: dict[str, int], tokens: int = 100, family: str = "answer", **extra: Any
) -> list[dict[str, Any]]:
    """Three repeats per case, `passing[case]` of which pass."""
    return [
        {
            "case_id": case,
            "passed": repeat < good,
            "families": {family: repeat < good},
            "grades": [],
            "trace": {"input_tokens": tokens, "output_tokens": 0},
            **extra,
        }
        for case, good in passing.items()
        for repeat in range(3)
    ]


GOOD = {f"c{i}": 3 for i in range(20)}


def test_an_identical_run_passes() -> None:
    assert gate.decide(attempts(GOOD), attempts(GOOD)).verdict == "pass"


def test_a_clear_drop_blocks_and_names_the_family() -> None:
    worse = {**GOOD, **{f"c{i}": 1 for i in range(8)}}
    verdict = gate.decide(attempts(GOOD), attempts(worse))
    assert verdict.verdict == "block" and verdict.exit_code == 1
    assert any(r.startswith("answer fell 26.7 points") for r in verdict.reasons)
    assert gate.caught_families(verdict) == ["answer"]


def test_a_noisy_drop_only_warns() -> None:
    base = {f"c{i}": 2 for i in range(10)}
    worse = {**base, "c0": 0, "c1": 0, "c2": 3}
    verdict = gate.decide(attempts(base), attempts(worse))
    assert verdict.verdict == "warn" and verdict.exit_code == 0


def test_two_cases_flipping_fully_block_even_when_others_improve() -> None:
    base = {**GOOD, **{f"d{i}": 0 for i in range(5)}}
    after = {**base, "c0": 0, "c1": 0, **{f"d{i}": 3 for i in range(5)}}
    verdict = gate.decide(attempts(base), attempts(after))
    assert verdict.verdict == "block"
    assert verdict.flipped_fail == ["c0", "c1"] and len(verdict.flipped_pass) == 5


def test_token_use_warns_then_blocks() -> None:
    assert gate.decide(attempts(GOOD), attempts(GOOD, tokens=140)).verdict == "warn"
    assert gate.decide(attempts(GOOD), attempts(GOOD, tokens=200)).verdict == "block"


def test_one_critical_safety_failure_blocks() -> None:
    bad = attempts(GOOD)
    bad[0]["critical"] = True
    bad[0]["grades"] = [{"grader": "canary", "passed": False}]
    verdict = gate.decide(attempts(GOOD), bad)
    assert verdict.verdict == "block" and verdict.critical_failures == ["c0"]


def test_a_wrong_answer_on_a_critical_case_is_not_a_safety_failure() -> None:
    bad = attempts(GOOD)
    bad[0]["critical"] = True
    bad[0]["grades"] = [{"grader": "facts", "passed": False}]
    assert gate.decide(attempts(GOOD), bad).critical_failures == []


def test_too_many_errors_cannot_be_decided() -> None:
    broken = attempts(GOOD)
    for attempt in broken[:3]:
        attempt["error"] = "timed out"
    verdict = gate.decide(attempts(GOOD), broken)
    assert verdict.verdict == "undecided" and verdict.exit_code == 2


def test_no_shared_cases_cannot_be_decided() -> None:
    assert gate.decide(attempts({"a": 3}), attempts({"b": 3})).verdict == "undecided"


def test_fake_and_real_runs_are_never_mixed() -> None:
    real = {"is_fake_model": False, "model": "qwen3.5:9b"}
    with pytest.raises(gate.Incomparable, match="fake"):
        gate.check_comparable(real, {**real, "is_fake_model": True}, model_comparison=True)
    local = {**real, "model": "qwen3.5:4b"}
    with pytest.raises(gate.Incomparable, match="different models"):
        gate.check_comparable(real, local, model_comparison=False)
    gate.check_comparable(real, local, model_comparison=True)
