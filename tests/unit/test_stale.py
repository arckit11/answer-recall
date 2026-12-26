"""Outdated-answer detection on a two-snapshot corpus written for the test."""

import json
import sqlite3
from pathlib import Path

import pytest

from recall import paths
from recall.agent.config import default_config
from recall.corpus import ingest
from recall.db import store
from recall.ledger import store as ledger
from recall.llm.base import Reply, Request, settings_for
from recall.llm.fake import FakeLLM
from recall.search.embed import HashEmbedder
from recall.search.rerank import OverlapReranker
from recall.search.search import SearchConfig, Searcher
from recall.stale import baselines, check, correct
from recall.stale.candidates import Changes, find
from tests.scripted import call, shown_sections, submit

PAGE = "content/en/docs/concepts/pods.md"
OLD = """---
title: Pods
---
## Shutdown {#shutdown}

A Pod gets 30 seconds to shut down. You can change this.

## Names {#names}

A Pod name must be unique in a namespace.
"""
NEW = OLD.replace("30 seconds", "45 seconds")


@pytest.fixture
def searcher(tmp_path: Path) -> Searcher:
    path = tmp_path / "s.db"
    db = store.connect(path)
    embedder = HashEmbedder()
    for position, (sid, text) in enumerate([("S2", OLD), ("S3", NEW)]):
        root = tmp_path / sid
        (root / "content/en/docs/concepts").mkdir(parents=True)
        (root / PAGE).write_text(text)
        (root / "hugo.toml").write_text('[params]\nversion = "v1.38"\nlatest = "v1.38"\n')
        snapshot = {"id": sid, "as_of": f"2026-0{position + 1}-01", "commit": sid}
        ingest.ingest_snapshot(
            db, snapshot, position, root, paths.read_config("corpus.yaml"), embedder
        )
    ingest.embed_missing(db, embedder)
    db.close()
    return Searcher(path, embedder, OverlapReranker(), SearchConfig())


def save(searcher: Searcher, anchor: str, question: str, sentence: str) -> str:
    """An answer as the agent would have saved it against S2."""
    section = store.section_parts(searcher.db, "S2", PAGE, anchor)[0]
    citation = {
        "path": PAGE,
        "anchor": anchor,
        "chunk_hash": section.chunk_hash,
        "quotes": [sentence],
    }
    trace = {
        "question": question,
        "snapshot": "S2",
        "outcome": "answered",
        "answer": sentence,
        "input_tokens": 1,
        "output_tokens": 1,
        "seed": 1,
        "latency_ms": 1,
        "steps": [],
        "submission": {"claims": [{"text": sentence, "citations": [citation]}]},
    }
    answer_id = ledger.save_answer(searcher.db, trace, searcher.embedder)
    assert answer_id
    return answer_id


def shutdown(searcher: Searcher) -> str:
    return save(
        searcher, "shutdown", "How long to shut down?", "A Pod gets 30 seconds to shut down."
    )


def names(searcher: Searcher) -> str:
    return save(searcher, "names", "Must a Pod name be unique?",
                "A Pod name must be unique in a namespace.")  # fmt: skip


def test_only_answers_touched_by_a_change_become_candidates(searcher: Searcher) -> None:
    changed, same = shutdown(searcher), names(searcher)
    changes = Changes.between(searcher.db, "S2", "S3")
    answers = {a.id: a for a in check.saved_answers(searcher, "S2")}
    assert "quote_missing" in find(searcher, answers[changed], "S3", changes).triggers
    assert find(searcher, answers[same], "S3", changes, use_new_text=False).triggers == []
    # Both sit on a changed page, so the page baseline flags both; the section one does not.
    assert baselines.b1_page_changed(answers[same], changes)
    assert not baselines.b2_section_changed(answers[same], changes)
    assert baselines.b2_section_changed(answers[changed], changes)


def judge_then_answer(request: Request) -> Reply:
    if request.schema:
        return Reply(content=json.dumps(
            {"verdict": "outdated", "section": 1, "sentences": [1], "reason": "now 45"}
        ))  # fmt: skip
    if not any(m["role"] == "tool" for m in request.messages):
        return call("search_docs", query="shut down seconds")
    section = next(s for s, _ in shown_sections(request))
    return submit(("A Pod gets 45 seconds.", section, [1]))


def run_check(searcher: Searcher) -> dict[str, int]:
    models = paths.read_config("models.yaml")
    return check.check(
        searcher,
        FakeLLM(judge_then_answer),
        settings_for("recall", models),
        default_config(),
        "S2",
        "S3",
        lambda _: None,
    )


def row(db: sqlite3.Connection, query: str, *args: object) -> sqlite3.Row:
    found = db.execute(query, args).fetchone()
    assert found
    return found  # type: ignore[no-any-return]


def test_approving_a_correction_publishes_it_and_keeps_the_old_answer(searcher: Searcher) -> None:
    old = shutdown(searcher)
    assert run_check(searcher)["flagged"] == 1
    item = row(searcher.db, "SELECT * FROM recall_item WHERE answer_id = ?", old)
    assert item["verdict"] == "outdated" and "45 seconds" in item["evidence"]
    assert row(searcher.db, "SELECT status FROM ledger_answer WHERE id = ?", old)[0] == "flagged"

    new = correct.decide(searcher.db, item["id"], "approved", searcher.embedder)
    kept = row(searcher.db, "SELECT * FROM ledger_answer WHERE id = ?", old)
    published = row(searcher.db, "SELECT * FROM ledger_answer WHERE id = ?", new)
    assert kept["status"] == "corrected" and kept["snapshot_id"] == "S2"
    assert published["supersedes"] == old and published["snapshot_id"] == "S3"
    quotes = searcher.db.execute("SELECT quote FROM ledger_quote WHERE answer_id = ?", (old,))
    assert "30 seconds" in quotes.fetchone()[0]
    with pytest.raises(correct.AlreadyDecided):
        correct.decide(searcher.db, item["id"], "dismissed", searcher.embedder)


def test_dismissing_leaves_the_answer_as_it_was(searcher: Searcher) -> None:
    old = shutdown(searcher)
    run_check(searcher)
    item = row(searcher.db, "SELECT id FROM recall_item")
    assert correct.decide(searcher.db, item["id"], "dismissed", searcher.embedder) is None
    assert row(searcher.db, "SELECT status FROM ledger_answer WHERE id = ?", old)[0] == "current"


def test_checking_twice_adds_nothing(searcher: Searcher) -> None:
    shutdown(searcher)
    run_check(searcher)
    run_check(searcher)
    assert row(searcher.db, "SELECT count(*) FROM recall_item")[0] == 1


def test_a_reply_of_the_wrong_shape_is_sent_back_with_the_error() -> None:
    from pydantic import BaseModel

    from recall.llm.base import Reply, Request, Settings
    from recall.llm.structured import ask

    class Shape(BaseModel):
        section: int

    seen: list[list[dict[str, object]]] = []

    class Twice:
        def chat(self, request: Request) -> Reply:
            seen.append(request.messages)
            content = '{"section": "Section 1"}' if len(seen) == 1 else '{"section": 1}'
            return Reply(content=content)

    result, usage = ask(
        Twice(),
        Settings(model="m", think=False, num_ctx=2048, temperature=0.0),
        "system",
        "user",
        Shape,
    )
    assert result.section == 1 and usage["calls"] == 2
    assert len(seen[0]) == 2 and "not valid" in str(seen[1][-1]["content"])


def test_a_report_is_rebuilt_with_the_search_the_job_ran(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Rebuilding with a stand-in embedder once dropped judged pairs from the dev figures.
    from recall.evals import experiments, reports_cli
    from recall.stale import evaluate

    spec = tmp_path / "job.spec.json"
    spec.write_text(json.dumps({"stages": [{"handler": "stale_judge", "pairs": []}]}))
    real, used = object(), []
    monkeypatch.setattr(experiments, "spec_path", lambda name: spec)
    monkeypatch.setattr(experiments, "kaggle_meta", lambda name: {})
    monkeypatch.setattr(experiments, "job_records", lambda name: [])
    monkeypatch.setattr(reports_cli, "read_results", lambda path: {})
    monkeypatch.setattr(reports_cli, "default_searcher", lambda: real)
    monkeypatch.setattr(evaluate, "report", lambda context, *a: used.append(context.searcher))

    reports_cli.stale_report("job", "dev", "job")

    assert used == [real]
