"""Search quality on a fixed slice, for CI: the real models on the small corpus in the repo.

It catches search being broken, not being a little worse. The measured figures are in
reports/search/.
"""

import sys
import tempfile
from pathlib import Path

from recall.evals import search_eval, selftest_fake
from recall.search.embed import FastEmbedder
from recall.search.rerank import FastReranker
from recall.search.search import SearchConfig, Searcher

# Set below what was measured on this slice when the check was written, to allow for hardware.
FLOOR = 0.8


def main() -> None:
    config = SearchConfig.load()
    embedder = FastEmbedder()
    with tempfile.TemporaryDirectory() as temporary:
        mini = selftest_fake.mini_searcher(Path(temporary), embedder)
        searcher = Searcher(mini.db_path, embedder, FastReranker(), config)
        result = search_eval.evaluate(searcher, selftest_fake.mini_cases())
    mode = "reranked" if config.use_rerank else "fused"
    found = result["modes"][mode]["recall@5"]["value"]
    ok = found >= FLOOR
    print(
        f"search check {'passed' if ok else 'FAILED'}: recall@5 {found:.3f} on "
        f"{result['questions']} fixed questions (floor {FLOOR})"
    )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
