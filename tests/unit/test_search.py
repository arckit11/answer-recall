import sqlite3

import pytest

from recall.db import store
from recall.evals import search_eval
from recall.evals.selftest_fake import mini_cases
from recall.search import fuse, keyword
from recall.search.search import MODES, Searcher


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("snapshot", ["S0", "S3"])
def test_results_never_cross_snapshots(searcher: Searcher, mode: str, snapshot: str) -> None:
    for query in ("ttl finished job", "immutable ConfigMap", "kube-node-lease", "--sidecar"):
        ids = searcher.search(query, snapshot, keep=50, mode=mode)  # type: ignore[arg-type]
        found = store.sections_by_ids(searcher.db, ids)
        assert {s.snapshot_id for s in found} <= {snapshot}


def test_every_term_is_quoted_so_punctuation_is_not_syntax(mini_db: sqlite3.Connection) -> None:
    expression = keyword.match_expression("What does --grace-period (AND spec.replicas) do?")
    assert expression == '"--grace-period" OR "spec.replicas"'
    assert keyword.search(mini_db, 'a "quoted" NEAR( thing*', "S3", 5, 1.0) is not None


def test_a_sentence_ending_still_matches_the_word(searcher: Searcher) -> None:
    with_stop = searcher.search("immutable.", "S3", mode="keyword")
    assert with_stop == searcher.search("immutable", "S3", mode="keyword") != []


def test_exact_code_tokens_are_boosted(mini_db: sqlite3.Connection) -> None:
    top = keyword.search(
        mini_db, "ttlSecondsAfterFinished .spec.ttlSecondsAfterFinished", "S3", 3, 1.0
    )
    bodies = [s.body for s in store.sections_by_ids(mini_db, top)]
    assert "ttlSecondsAfterFinished" in bodies[0]


def test_reciprocal_rank_fusion() -> None:
    assert fuse.rrf([[1, 2, 3], [3, 4]], k=60) == [3, 1, 2, 4]


def test_reversing_the_reranker_changes_the_order(searcher: Searcher) -> None:
    normal = searcher.search("immutable ConfigMap", "S3", keep=6)
    config = searcher.config.with_changes(reverse_rerank=True)
    assert searcher.with_config(config).search("immutable ConfigMap", "S3", keep=6) != normal


def test_search_metrics_on_known_rankings() -> None:
    gold = {("a", "1"), ("b", "2")}
    out = search_eval.metrics([("x", "0"), ("a", "1"), ("y", "0")], gold)
    assert out["recall@5"] == 0.5 and out["mrr@10"] == 0.5
    perfect = search_eval.metrics([("a", "1"), ("b", "2")], gold)
    assert perfect["ndcg@10"] == 1.0


def test_the_search_comparison_covers_four_modes(searcher: Searcher) -> None:
    out = search_eval.evaluate(searcher, mini_cases())
    assert set(out["modes"]) == set(MODES) and out["questions"] == 6
    assert set(out["against_keyword"]) == {"vector", "fused", "reranked"}
