"""The search pipeline: keyword and vector, fused, then reranked."""

import sqlite3
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

from recall import paths
from recall.db import store
from recall.search import fuse, keyword, vector
from recall.search.embed import Embedder
from recall.search.rerank import Reranker

Mode = Literal["keyword", "vector", "fused", "reranked"]
MODES: tuple[Mode, ...] = ("keyword", "vector", "fused", "reranked")


@dataclass(frozen=True)
class SearchConfig:
    keyword_top: int = 40
    vector_top: int = 40
    rrf_k: int = 60
    rerank_top: int = 30
    keep: int = 6
    term_boost: float = 1.0
    use_rerank: bool = True
    reverse_rerank: bool = False  # only mutant M04 turns this on

    @classmethod
    def load(cls, raw: dict[str, Any] | None = None) -> "SearchConfig":
        raw = raw or paths.read_config("search.yaml")
        return cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})

    def with_changes(self, **changes: Any) -> "SearchConfig":
        return replace(self, **changes)


class Searcher:
    def __init__(
        self,
        db_path: Path | str,
        embedder: Embedder,
        reranker: Reranker | None,
        config: SearchConfig,
    ) -> None:
        self.db_path = db_path
        self.embedder = embedder
        self.reranker = reranker
        self.config = config
        self.local = threading.local()

    @property
    def db(self) -> sqlite3.Connection:
        """One connection per thread: the agent runner searches from several at once."""
        if not hasattr(self.local, "db"):
            self.local.db = store.connect(self.db_path)
        connection: sqlite3.Connection = self.local.db
        return connection

    def with_config(self, config: SearchConfig) -> "Searcher":
        return Searcher(self.db_path, self.embedder, self.reranker, config)

    def search(
        self,
        query: str,
        snapshot: str,
        keep: int | None = None,
        mode: Mode | None = None,
    ) -> list[int]:
        config = self.config
        keep = keep or config.keep
        mode = mode or ("reranked" if config.use_rerank else "fused")
        words: list[int] = []
        meaning: list[int] = []
        if mode != "vector":
            words = keyword.search(self.db, query, snapshot, config.keyword_top, config.term_boost)
        if mode != "keyword":
            meaning = vector.search(
                self.db, self.embedder.query(query), snapshot, config.vector_top
            )
        if mode == "keyword":
            return words[:keep]
        if mode == "vector":
            return meaning[:keep]
        fused = fuse.rrf([words, meaning], config.rrf_k)
        if mode == "fused" or self.reranker is None or not fused:
            return fused[:keep]
        # Anything past the reranked head keeps its fused order.
        head, tail = fused[: config.rerank_top], fused[config.rerank_top :]
        scores = self.reranker.scores(query, self._texts(head))
        sign = -1 if config.reverse_rerank else 1
        order = sorted(range(len(head)), key=lambda i: (-sign * scores[i], i))
        return ([head[i] for i in order] + tail)[:keep]

    def _texts(self, ids: list[int]) -> list[str]:
        marks = ",".join("?" * len(ids))
        rows = self.db.execute(
            "SELECT s.id, c.embed_text FROM section s JOIN chunk c ON c.hash = s.chunk_hash "
            f"WHERE s.id IN ({marks})",
            ids,
        )
        found = {r["id"]: r["embed_text"] for r in rows}
        return [found[i] for i in ids]


def default_searcher(db_path: Path | str | None = None) -> Searcher:
    from recall.search.embed import FastEmbedder
    from recall.search.rerank import FastReranker

    config = SearchConfig.load()
    # Loaded even when `use_rerank` is off, for the search comparison and mutant M04.
    return Searcher(db_path or paths.db_path(), FastEmbedder(), FastReranker(), config)
