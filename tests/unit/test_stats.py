import pytest

from recall.evals import stats


def test_interval_of_a_constant_has_no_width() -> None:
    assert stats.mean_interval([0.5] * 20) == stats.Interval(0.5, 0.5, 0.5)


def test_interval_matches_the_binomial_spread() -> None:
    interval = stats.mean_interval([1.0] * 50 + [0.0] * 50)
    assert interval.value == 0.5
    # Standard error is 0.05, so the 95% interval is close to 0.40 to 0.60.
    assert interval.low == pytest.approx(0.40, abs=0.015)
    assert interval.high == pytest.approx(0.60, abs=0.015)


def test_paired_difference_uses_shared_cases_only() -> None:
    change = stats.paired_difference({"a": 1, "b": 1, "c": 0}, {"a": 0, "b": 0, "d": 1})
    assert change == stats.Interval(-1.0, -1.0, -1.0)


def test_precision_recall_f1() -> None:
    truth = [True, True, True, False, False]
    flagged = [True, True, False, True, False]
    out = stats.precision_recall_f1(truth, flagged)
    assert out == pytest.approx({"precision": 2 / 3, "recall": 2 / 3, "f1": 2 / 3})
    assert stats.precision_recall_f1([True], [False])["precision"] is None
    assert stats.precision_recall_f1([True, False], [False, True])["f1"] == 0.0


def test_perfect_detection_has_a_tight_interval() -> None:
    out = stats.prf_intervals([True, False] * 20, [True, False] * 20)
    assert out["f1"] == {"value": 1.0, "low": 1.0, "high": 1.0}


def test_cohen_kappa_known_values() -> None:
    assert stats.cohen_kappa(["y", "n"] * 5, ["y", "n"] * 5) == 1.0
    # 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no: the textbook value is 0.4.
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert stats.cohen_kappa(a, b) == pytest.approx(0.4)
    assert stats.cohen_kappa([], []) is None
