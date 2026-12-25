"""Cross-encoder reranking on the CPU."""

import re
from typing import Protocol

from recall import paths


class Reranker(Protocol):
    def scores(self, query: str, passages: list[str]) -> list[float]: ...


class FastReranker:
    def __init__(self, model: str | None = None) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        name = model or paths.read_config("search.yaml")["rerank_model"]
        self.model = TextCrossEncoder(name, cache_dir=str(paths.MODEL_CACHE))

    def scores(self, query: str, passages: list[str]) -> list[float]:
        return [float(s) for s in self.model.rerank(query, passages, batch_size=8)]


class OverlapReranker:
    """For tests: share of the query's words that the passage contains."""

    def scores(self, query: str, passages: list[str]) -> list[float]:
        wanted = set(re.findall(r"\w+", query.lower()))
        return [
            len(wanted & set(re.findall(r"\w+", p.lower()))) / max(len(wanted), 1) for p in passages
        ]
