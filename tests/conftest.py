import sqlite3
from pathlib import Path
from typing import Any

import pytest

from recall import paths
from recall.corpus import ingest
from recall.db import store
from recall.search.embed import HashEmbedder
from recall.search.rerank import OverlapReranker
from recall.search.search import SearchConfig, Searcher

FIXTURE = Path(__file__).parent / "fixtures" / "mini_corpus"
FIXTURE_SNAPSHOTS = [
    {"id": "S0", "as_of": "2025-07-01", "commit": "fixture-s0"},
    {"id": "S3", "as_of": "2026-12-25", "commit": "fixture-s3"},
]


def build_mini_db(path: Path | str, embedder: Any) -> sqlite3.Connection:
    config = paths.read_config("corpus.yaml")
    db = store.connect(path)
    for position, snapshot in enumerate(FIXTURE_SNAPSHOTS):
        ingest.ingest_snapshot(db, snapshot, position, FIXTURE / snapshot["id"], config, embedder)
    ingest.embed_missing(db, embedder)
    return db


@pytest.fixture(scope="session")
def mini_db_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("corpus") / "mini.db"
    build_mini_db(path, HashEmbedder()).close()
    return path


@pytest.fixture
def mini_db(mini_db_path: Path) -> sqlite3.Connection:
    return store.connect(mini_db_path)


@pytest.fixture
def searcher(mini_db_path: Path) -> Searcher:
    config = SearchConfig(keep=4)
    return Searcher(mini_db_path, HashEmbedder(), OverlapReranker(), config)
