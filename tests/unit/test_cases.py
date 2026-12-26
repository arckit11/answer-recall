import json
import sqlite3
from pathlib import Path

import pytest

from recall.db import store
from recall.db.store import Section
from recall.evals import cases as C
from recall.evals import draft, sample
from recall.evals.selftest_fake import mini_cases


def section(*sentences: str) -> Section:
    body = " ".join(sentences)
    return Section(1, "S2", "p.md", "a", 0, ["T"], "u", "h", body, list(sentences), 10)


PODS = section("A Pod is granted a grace period of 30 seconds by default.", "You can change it.")


def fact(phrase: str = "30 seconds", sentences: tuple[int, ...] = (1,)) -> draft.DraftFact:
    return draft.DraftFact(text="f", key_phrases=[phrase], section=1, sentences=list(sentences))


def test_code_turns_sentence_numbers_into_exact_quotes() -> None:
    facts, gold, used = draft.build_facts([fact()], [PODS], "How long is the grace period?")
    assert gold[0].quote == PODS.sentences[0] and used == [1]
    assert C.matches(facts[0], "It gets 30-seconds.") and not C.matches(facts[0], "130 seconds")


@pytest.mark.parametrize(
    ("bad", "question", "reason"),
    [
        (fact("45 seconds"), "How long?", "no accept pattern"),
        (fact(), "Is the grace period 30 seconds?", "gives the answer away"),
        (fact(sentences=(9,)), "How long?", "does not exist"),
    ],
)
def test_code_rejects_bad_drafts(bad: draft.DraftFact, question: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        draft.build_facts([bad], [PODS], question)


@pytest.mark.parametrize(
    "question",
    [
        "What does this section say about grace?",
        "Is a Pod granted a grace period of 30 seconds by default or not?",
        "Grace period",
    ],
)
def test_unusable_questions_are_rejected(question: str) -> None:
    assert draft.question_problem(question, [PODS])


def test_held_out_files_are_locked_outside_release_and_review(tmp_path: Path) -> None:
    with pytest.raises(C.HeldoutLocked):
        C.load_cases("heldout", root=tmp_path)
    with pytest.raises(C.HeldoutLocked):
        C.load_pairs("heldout", root=tmp_path)
    assert C.load_cases("heldout", "validate", tmp_path) == []
    with pytest.raises(ValueError, match="unknown suite"):
        C.suite("heldout", tmp_path)


def test_validate_accepts_good_cases_and_names_bad_ones(
    mini_db: sqlite3.Connection, tmp_path: Path
) -> None:
    good = [c for c in mini_cases() if c.type != "hostile"]
    C.write_cases("dev", good, tmp_path)
    assert C.validate(mini_db, tmp_path) == []

    broken = [c.model_copy(deep=True) for c in good]
    broken[0].gold[0].quote = "Invented sentence."
    broken[1].question = broken[2].question
    other = good[0].model_copy(update={"id": "h1", "split": "heldout"}, deep=True)
    C.write_cases("dev", broken, tmp_path)
    C.write_cases("heldout", [other], tmp_path)
    problems = "\n".join(C.validate(mini_db, tmp_path))
    assert "mini-01: quote not in S3" in problems
    assert "same question as" in problems
    assert "page in both question splits" in problems


def test_a_page_belongs_to_one_split_only() -> None:
    splits = [sample.split_of(f"content/en/docs/concepts/page-{i}.md") for i in range(500)]
    assert 0.3 < splits.count("heldout") / 500 < 0.5
    assert sample.split_of("a.md") == sample.split_of("a.md")


def test_sampling_spreads_over_topics() -> None:
    import random

    many = [
        Section(i, "S2", f"content/en/docs/{'a' if i < 90 else 'b'}/x/{i}.md", "s", 0, [], "", "",
                "", [], 100)
        for i in range(100)
    ]  # fmt: skip
    picked = sample.spread(many, 10, random.Random(1))
    assert sum("/docs/b/" in s.path for s in picked) == 5


def test_whole_section_joins_parts_and_numbers_across_them(mini_db: sqlite3.Connection) -> None:
    row = mini_db.execute(
        "SELECT path, anchor FROM section WHERE snapshot_id = 'S3' AND part = 1 LIMIT 1"
    ).fetchone()
    assert row, "the fixture needs a section long enough to have two parts"
    parts = store.section_parts(mini_db, "S3", row["path"], row["anchor"])
    whole = store.whole_section(mini_db, "S3", row["path"], row["anchor"])
    assert whole and len(whole.sentences) == sum(len(p.sentences) for p in parts)


def test_a_draft_job_is_refused_after_the_database_is_rebuilt(
    tmp_path: Path, mini_db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from recall import paths
    from recall.db import store
    from recall.evals import build

    monkeypatch.setenv("RECALL_DB", str(mini_db_path))
    monkeypatch.setattr(paths, "DATA", tmp_path)
    (tmp_path / "jobs").mkdir()
    spec = tmp_path / "jobs" / "cases.spec.json"
    spec.write_text(json.dumps({"layout": "from-another-database"}))
    with pytest.raises(ValueError, match="rebuilt"):
        build.load_job("cases")
    spec.write_text(json.dumps({"layout": store.layout_hash(store.connect())}))
    assert build.load_job("cases")[0]["layout"]
