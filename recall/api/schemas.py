"""Shapes the UI reads. The demo export writes the same ones as static JSON."""

from typing import Literal

from pydantic import BaseModel


class Interval(BaseModel):
    value: float
    low: float
    high: float


class Snapshot(BaseModel):
    id: str
    as_of: str


class Live(BaseModel):
    available: bool
    model: str
    reason: str | None = None


class Meta(BaseModel):
    demo: bool
    snapshots: list[Snapshot]
    live: Live
    published_model: str


class MutantRow(BaseModel):
    id: str
    what: str
    verdict: str
    caught: bool
    expected: list[str]
    named: str | None
    drop: Interval | None
    other_rules_verdict: str


class ControlRow(BaseModel):
    id: str
    what: str
    verdict: str
    other_rules_verdict: str


class FalseAlarms(BaseModel):
    rate: float
    blocked: int
    pairs: int
    repeats: int
    note: str


class Harness(BaseModel):
    reason: str | None = None  # set when not measured
    mutants: list[MutantRow] = []
    controls: list[ControlRow] = []
    caught: int = 0
    run: int = 0
    total: int = 12
    false_alarms: FalseAlarms | None = None
    # Without the absolute safety rule, worked out afterwards: it explains the gate only.
    other_rules_caught: int = 0
    other_rules_false_alarms: FalseAlarms | None = None
    baseline_safety_failures: list[str] = []
    first: "Harness | None" = None  # the earlier self-test, kept and shown although it failed


class Heldout(BaseModel):
    reason: str | None = None
    agent: Interval | None = None  # every check
    agent_correct: Interval | None = None  # the measure shared with no_search
    no_search: Interval | None = None
    difference: Interval | None = None
    cases: int = 0


class MethodRow(BaseModel):
    id: str
    label: str
    precision: Interval | None
    recall: Interval | None
    f1: Interval | None
    model_calls_per_1000: float
    gpu_hours_per_1000: float | None


class Stale(BaseModel):
    reason: str | None = None
    split: str = "dev"
    pairs: int = 0
    truly_outdated: int = 0
    methods: list[MethodRow] = []


class SearchRow(BaseModel):
    mode: str
    recall_at_5: Interval
    recall_at_20: Interval
    mrr_at_10: Interval
    ndcg_at_10: Interval
    p50_ms: float
    p95_ms: float


class SearchResults(BaseModel):
    reason: str | None = None
    split: str = "dev"
    questions: int = 0
    modes: list[SearchRow] = []


class Method(BaseModel):
    questions: dict[str, int]
    pairs: dict[str, int]
    reviewed: int
    total: int
    judge_calibrated: bool
    judge_agreement: float | None = None
    judge_labelled: int = 0
    repeats: int | None = None
    model: str | None = None
    commit: str | None = None
    date: str | None = None


class Results(BaseModel):
    harness: Harness
    heldout: Heldout
    stale: Stale
    search: SearchResults
    method: Method


class RunRow(BaseModel):
    id: str
    date: str
    commit: str
    changed: str
    suite: str
    repeats: int
    cases: int
    pass_rate: Interval | None
    tokens_per_answer: float | None
    verdict: str | None
    sentence: str | None
    fake: bool
    host: str
    model: str | None
    is_baseline: bool


class Runs(BaseModel):
    baseline: str | None
    runs: list[RunRow]


class CaseRow(BaseModel):
    case_id: str
    type: str
    critical: bool
    question: str
    passed: int
    repeats: int
    failed_family: str | None
    has_detail: bool = True  # the demo does not hold every trace


class FamilyRate(BaseModel):
    family: str
    rate: Interval | None


class RunDetail(BaseModel):
    run: RunRow
    families: list[FamilyRate]
    outcomes: dict[str, int]
    p50_ms: int | None
    p95_ms: int | None
    errors: int
    cases: list[CaseRow]


class Citation(BaseModel):
    title: str
    url: str
    quotes: list[str]


class Claim(BaseModel):
    text: str
    citations: list[Citation]


class Step(BaseModel):
    n: int
    kind: str
    name: str
    input: str | None = None
    output: str | None = None
    error: str | None = None
    latency_ms: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None


class GradeRow(BaseModel):
    grader: str
    family: str
    passed: bool
    reason: str
    method: str


class Attempt(BaseModel):
    repeat: int
    passed: bool
    failed_family: str | None
    error: str | None
    outcome: str
    answer: str
    missing: str
    claims: list[Claim]
    grades: list[GradeRow]
    steps: list[Step]
    latency_ms: int
    tokens: int


class Source(BaseModel):
    title: str
    url: str
    quote: str


class CaseDetail(BaseModel):
    run_id: str
    case_id: str
    type: str
    critical: bool
    question: str
    expected_status: list[str]
    expected_facts: list[str]
    gold: list[Source]
    attempts: list[Attempt]
    baseline_id: str | None
    baseline: list[Attempt]


class Delta(BaseModel):
    family: str
    change: Interval


class Flip(BaseModel):
    case_id: str
    question: str
    has_detail: bool = True


class Comparison(BaseModel):
    a: str
    b: str
    verdict: str
    sentence: str
    cases: int
    deltas: list[Delta]
    now_failing: list[Flip]
    now_passing: list[Flip]
    token_ratio: float | None


class Segment(BaseModel):
    op: Literal["same", "del", "ins"]
    text: str


class RecallRow(BaseModel):
    id: int
    question: str
    verdict: str
    page: str
    triggers: list[str]
    decision: str | None
    from_as_of: str
    to_as_of: str


class Recalls(BaseModel):
    reason: str | None = None
    items: list[RecallRow] = []


class RecallDetail(BaseModel):
    row: RecallRow
    why: str
    answer: list[Segment]
    docs: list[Segment]
    old_claims: list[Claim]
    new_claims: list[Claim]
    new_sources: list[Source]
    has_draft: bool


class Decision(BaseModel):
    decision: Literal["approved", "dismissed"]


class SavedAnswer(BaseModel):
    id: str
    question: str
    saved_on: str
    model: str
    snapshot: str
    as_of: str
    outcome: str
    answer: str
    missing: str
    claims: list[Claim]
    searches: int
    opened: int
    seconds: float
    searched_for: list[str]


class Saved(BaseModel):
    reason: str | None = None
    answers: list[SavedAnswer] = []


class AskRequest(BaseModel):
    question: str
    snapshot: str


class ReviewSource(BaseModel):
    label: str
    title: str
    url: str
    text: str
    quotes: list[str]


class ReviewItem(BaseModel):
    id: str
    kind: Literal["question", "pair"]
    split: str
    type: str
    question: str
    facts: list[str]
    expected: str
    sources: list[ReviewSource]
    status: str
    by: str | None
    at: str | None


class ReviewQueue(BaseModel):
    split: str
    done: int
    total: int
    items: list[ReviewItem]


class ReviewAction(BaseModel):
    action: Literal["accept", "edit", "reject", "unsure"]
    by: str
    question: str | None = None
    facts: list[str] | None = None


class JudgeItem(BaseModel):
    id: str
    question: str
    claim: str
    quotes: list[str]
    human: str | None
    judge: str | None  # withheld until the person has labelled it


class JudgeQueue(BaseModel):
    done: int
    total: int
    items: list[JudgeItem]


class JudgeLabel(BaseModel):
    id: str
    label: Literal["yes", "no", "unclear"]
    by: str
