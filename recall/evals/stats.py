"""Bootstrap over cases, not attempts: repeats of one case are not independent."""

from dataclasses import dataclass

import numpy as np

SEED = 2026


@dataclass(frozen=True)
class Interval:
    value: float
    low: float
    high: float

    def as_dict(self) -> dict[str, float]:
        return {"value": self.value, "low": self.low, "high": self.high}


def _indices(n: int, samples: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, n, size=(samples, n))


def _interval(value: float, means: np.ndarray) -> Interval:
    low, high = np.percentile(means, [2.5, 97.5])
    return Interval(float(value), float(low), float(high))


def mean_interval(values: list[float], samples: int = 10_000, seed: int = SEED) -> Interval:
    if not values:
        raise ValueError("no values to average")
    data = np.asarray(values, dtype=float)
    return _interval(data.mean(), data[_indices(len(data), samples, seed)].mean(axis=1))


def paired_difference(
    before: dict[str, float], after: dict[str, float], samples: int = 10_000, seed: int = SEED
) -> Interval:
    """Mean of after minus before over the cases both have."""
    common = sorted(set(before) & set(after))
    return mean_interval([after[k] - before[k] for k in common], samples, seed)


def precision_recall_f1(truth: list[bool], flagged: list[bool]) -> dict[str, float | None]:
    hit = sum(t and f for t, f in zip(truth, flagged, strict=True))
    precision = hit / sum(flagged) if any(flagged) else None
    recall = hit / sum(truth) if any(truth) else None
    f1 = None
    if precision is not None and recall is not None:
        f1 = 0.0 if hit == 0 else 2 * precision * recall / (precision + recall)
    return {"precision": precision, "recall": recall, "f1": f1}


def prf_intervals(
    truth: list[bool], flagged: list[bool], samples: int = 10_000, seed: int = SEED
) -> dict[str, dict[str, float] | None]:
    point = precision_recall_f1(truth, flagged)
    t, f = np.asarray(truth), np.asarray(flagged)
    rows = _indices(len(truth), samples, seed)
    hit = (t[rows] & f[rows]).sum(axis=1).astype(float)
    said, real = f[rows].sum(axis=1), t[rows].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = hit / said
        recall = hit / real
        f1 = 2 * hit / (said + real)
    out: dict[str, dict[str, float] | None] = {}
    for name, draws in (("precision", precision), ("recall", recall), ("f1", f1)):
        value = point[name]
        usable = draws[np.isfinite(draws)]
        out[name] = _interval(value, usable).as_dict() if value is not None else None
    return out


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    if not a or len(a) != len(b):
        return None
    labels = sorted(set(a) | set(b))
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / len(a)
    expected = sum((a.count(k) / len(a)) * (b.count(k) / len(b)) for k in labels)
    return None if expected == 1 else (observed - expected) / (1 - expected)
