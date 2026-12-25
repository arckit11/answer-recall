import sqlite3
from pathlib import Path

from recall.corpus import diff, ingest
from recall.db import store
from recall.search.embed import HashEmbedder
from tests.conftest import build_mini_db


def counts(db: sqlite3.Connection) -> list[int]:
    tables = ("snapshot", "chunk", "chunk_words", "chunk_term", "section")
    return [db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables]


def test_ingesting_twice_adds_nothing(tmp_path: Path) -> None:
    first = counts(build_mini_db(tmp_path / "a.db", HashEmbedder()))
    second = counts(build_mini_db(tmp_path / "a.db", HashEmbedder()))
    assert first == second
    assert first[0] == 2 and first[4] > 40


def test_unchanged_text_is_stored_once_and_quotes_are_exact(mini_db: sqlite3.Connection) -> None:
    sections, chunks = counts(mini_db)[4], counts(mini_db)[1]
    assert chunks < sections
    for section in store.snapshot_sections(mini_db, "S3"):
        assert section.sentences
        assert all(sentence in section.body for sentence in section.sentences)
        assert "{{<" not in section.body


def test_code_tokens_are_kept_whole() -> None:
    found = ingest.terms("Use `--grace-period` with spec.replicas on a PodDisruptionBudget.")
    assert {"--grace-period", "spec.replicas", "poddisruptionbudget"} <= found


def test_page_url() -> None:
    assert ingest.page_url("content/en/docs/concepts/_index.md") == (
        "https://kubernetes.io/docs/concepts/"
    )


def test_diff_accounts_for_every_section(mini_db: sqlite3.Connection) -> None:
    changes = diff.diff(mini_db, "S0", "S3")
    old = diff.section_texts(mini_db, "S0")
    new = diff.section_texts(mini_db, "S3")
    assert sorted(c.old for c in changes if c.old) == sorted(old)
    assert sorted(c.new for c in changes if c.new) == sorted(new)
    assert all(
        old[c.old] == new[c.new] for c in changes if c.kind == "unchanged" and c.old and c.new
    )
