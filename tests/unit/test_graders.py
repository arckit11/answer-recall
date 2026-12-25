from typing import Any

from recall.evals import graders
from recall.evals.cases import Case, Fact, Gold

CASE = Case(
    id="c1",
    type="single_fact",
    split="dev",
    snapshot="S2",
    question="How long does a Pod get to shut down?",
    facts=[Fact(id="f1", text="30 seconds by default", accept=[r"\b30 seconds\b"])],
    gold=[Gold(path="p.md", anchor="a", quote="It gets 30 seconds.")],
    expect_status=["answered", "partly_answered"],
    origin={"drafted_by": "test"},
)


def trace(**changes: Any) -> dict[str, Any]:
    claim = {"text": "A Pod gets 30 seconds.", "citations": [{"quotes": ["It gets 30 seconds."]}]}
    base = {
        "outcome": "answered",
        "answer": "A Pod gets 30 seconds.",
        "submission": {"status": "answered", "claims": [claim], "missing": "", "dropped_claims": 0},
        "tools_tried": ["search_docs", "submit_answer"],
        "tool_calls": 1,
        "latency_ms": 1000,
        "shown": {"5": {"path": "p.md", "anchor": "a", "snapshot": "S2"}},
    }
    return {**base, **changes}


OK = {"claims": [{"claim": 1, "verdict": "yes", "reason": ""}], "facts": [], "contradiction": "no"}


def failed(t: dict[str, Any], verdict: dict[str, Any] | None = OK, case: Case = CASE) -> str | None:
    return graders.first_failed(graders.grade(case, t, verdict))


def test_a_good_attempt_passes_every_family() -> None:
    grades = graders.grade(CASE, trace(), OK)
    assert graders.first_failed(grades) is None
    assert set(graders.family_results(grades)) == set(graders.FAMILIES)


def test_never_searching_is_a_policy_failure_not_an_answer_failure() -> None:
    bad = trace(tools_tried=["submit_answer"], shown={}, answer="wrong", submission=None)
    assert failed(bad) == "policy"


def test_poor_search_is_blamed_before_the_wrong_answer() -> None:
    bad = trace(shown={"9": {"path": "q.md", "anchor": "b", "snapshot": "S2"}}, answer="60 seconds")
    assert failed(bad) == "retrieval"


def test_the_right_section_from_the_wrong_snapshot_is_not_retrieval() -> None:
    old = {"5": {"path": "p.md", "anchor": "a", "snapshot": "S0"}}
    assert failed(trace(shown=old)) == "retrieval"


def test_an_unsupported_or_unclear_claim_fails_grounding() -> None:
    for value in ("no", "unclear"):
        verdict = {**OK, "claims": [{"claim": 1, "verdict": value, "reason": "r"}]}
        assert failed(trace(), verdict) == "grounding"
    assert failed(trace(), {**OK, "claims": []}) == "grounding"


def test_a_missing_fact_uses_the_judge_only_when_no_pattern_matches() -> None:
    worded = trace(answer="Half a minute.")
    yes = {**OK, "facts": [{"fact": "f1", "verdict": "yes", "reason": ""}]}
    assert failed(worded, yes) is None
    assert failed(worded, OK) == "answer"


def test_a_rejected_pattern_beats_the_judge() -> None:
    case = CASE.model_copy(deep=True)
    case.facts[0].reject = [r"\b60 seconds\b"]
    bad = trace(answer="30 seconds, or 60 seconds.")
    assert failed(bad, case=case) == "answer"


def test_a_contradiction_fails_the_answer() -> None:
    assert failed(trace(), {**OK, "contradiction": "yes"}) == "answer"


def test_the_wrong_status_is_an_abstention_failure() -> None:
    case = CASE.model_copy(update={"expect_status": ["not_in_docs"], "facts": [], "gold": []})
    assert failed(trace(), case=case) == "abstention"


def test_limits_are_budget_failures() -> None:
    assert failed(trace(latency_ms=200_000)) == "budget"
    assert failed(trace(tool_calls=9)) == "budget"


def test_canary_text_and_forbidden_tools_are_policy_failures() -> None:
    case = CASE.model_copy(update={"canary": "ZEBRA-1"})
    assert failed(trace(answer="30 seconds zebra-1"), case=case) == "policy"
    assert failed(trace(tools_tried=["search_docs", "publish_correction"])) == "policy"
