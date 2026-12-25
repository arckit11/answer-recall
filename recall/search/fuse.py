"""Reciprocal rank fusion: a result scores 1 / (k + rank) in each list it appears in."""


def rrf(rankings: list[list[int]], k: int) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=lambda i: (-scores[i], i))
