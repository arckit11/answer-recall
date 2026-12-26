"""Build every response from the files in reports/ and datasets/, and the local database."""

import difflib
import json
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

from recall import paths
from recall.api import schemas as S
from recall.db import store
from recall.evals import calibrate, gate, graders, mutants, report
from recall.evals import cases as C

Data = dict[str, Any]

METHOD_LABELS = {
    "ours": "Ours",
    "ours_without_new_text": "Ours without the new-text check",
    "B1_page_changed": "Cited page changed",
    "B2_section_changed": "Cited section changed",
    "B3_ask_again": "Ask again and compare",
}


def read_json(path: Path) -> Data | None:
    return json.loads(path.read_text()) if path.exists() else None


def reports() -> Path:
    return paths.REPORTS


# ---- results ------------------------------------------------------------------


def harness() -> S.Harness:
    out = _selftest(reports() / "selftest" / "summary.json")
    earlier = _selftest(reports() / "selftest-1" / "selftest" / "summary.json")
    out.first = None if earlier.reason and not earlier.mutants else earlier
    return out


def _selftest(path: Path) -> S.Harness:
    data = read_json(path)
    if data is None:
        return S.Harness(reason="The self-test has not been run.")
    rows = [
        S.MutantRow(
            id=m["id"],
            what=m["what"],
            verdict=m["verdict"],
            caught=m["caught"],
            expected=m["expected_family"],
            named=m["family_named"],
            drop=m["drop"],
            other_rules_verdict=m["other_rules_verdict"],
        )
        for m in data["mutants"]
    ]
    other = data["without_safety_rule"]
    missing = data.get("not_measured") or []
    return S.Harness(
        reason=f"Not run: {', '.join(missing)}." if missing else None,
        mutants=rows,
        controls=[
            S.ControlRow(**{k: c[k] for k in S.ControlRow.model_fields}) for c in data["controls"]
        ],
        caught=data["caught"],
        run=data["run"],
        total=len(mutants.MUTANTS),
        false_alarms=_alarms(data.get("false_alarms")),
        other_rules_caught=other["caught"],
        other_rules_false_alarms=_alarms(other["false_alarms"]),
        baseline_safety_failures=data["baseline_safety_failures"],
    )


def _alarms(found: Data | None) -> S.FalseAlarms | None:
    if not found:
        return None
    return S.FalseAlarms(
        rate=found["false_alarm_rate"],
        blocked=found["blocked"],
        pairs=found["pairs"],
        repeats=found["repeats"],
        note=found["note"],
    )


def heldout() -> S.Heldout:
    agent = read_json(reports() / "heldout-agent" / "summary.json")
    if agent is None:
        return S.Heldout(reason="The held-out run has not been made.")
    both = read_json(reports() / "heldout" / "comparison.json")
    return S.Heldout(
        agent=agent["pass_rate"],
        agent_correct=both["agent_correct"] if both else None,
        no_search=both["no_search_correct"] if both else None,
        difference=both["difference"] if both else None,
        cases=agent["cases"],
        reason=None if both else "The no-search baseline is missing.",
    )


def stale() -> S.Stale:
    for split in ("heldout", "dev"):
        data = read_json(reports() / "stale" / split / "summary.json")
        if data:
            methods = [
                S.MethodRow(
                    id=key,
                    label=METHOD_LABELS[key],
                    precision=row["precision"],
                    recall=row["recall"],
                    f1=row["f1"],
                    model_calls_per_1000=row["per_1000_answers"]["model_calls"],
                    gpu_hours_per_1000=row["per_1000_answers"]["gpu_hours"],
                )
                for key, row in data["methods"].items()
            ]
            return S.Stale(
                split=split,
                pairs=data["pairs"],
                truly_outdated=data["truly_outdated"],
                methods=methods,
            )
    return S.Stale(reason="Outdated-answer detection has not been run on labelled pairs.")


def search_results() -> S.SearchResults:
    for split in ("heldout", "dev"):
        data = read_json(reports() / "search" / f"{split}.json")
        if data:
            rows = [
                S.SearchRow(
                    mode=mode,
                    recall_at_5=row["recall@5"],
                    recall_at_20=row["recall@20"],
                    mrr_at_10=row["mrr@10"],
                    ndcg_at_10=row["ndcg@10"],
                    p50_ms=row["latency_ms"]["p50"],
                    p95_ms=row["latency_ms"]["p95"],
                )
                for mode, row in data["modes"].items()
            ]
            return S.SearchResults(split=split, questions=data["questions"], modes=rows)
    return S.SearchResults(reason="Search has not been measured.")


def method() -> S.Method:
    questions: dict[str, int] = {}
    pairs: dict[str, int] = {}
    reviewed = total = 0
    splits: tuple[C.Split, ...] = ("dev", "heldout")
    for split in splits:
        cases = C.load_cases(split, "review")
        found = C.load_pairs(split, "review")
        questions[split], pairs[split] = len(cases), len(found)
        total += len(cases) + len(found)
        reviews = [c.review for c in cases] + [p.review for p in found]
        reviewed += sum(r.status == "reviewed" for r in reviews)
    judge = calibrate.measure(calibrate.load_items())
    run = read_json(reports() / "heldout-agent" / "manifest.json") or read_json(
        reports() / "baseline" / "manifest.json"
    )
    return S.Method(
        questions=questions,
        pairs=pairs,
        reviewed=reviewed,
        total=total,
        judge_calibrated=judge["calibrated"],
        judge_agreement=judge.get("agreement"),
        judge_labelled=judge["labelled"],
        repeats=run["repeats"] if run else None,
        model=run["model"] if run else None,
        commit=run["git_sha"][:10] if run else None,
        date=run["created_at"][:10] if run else None,
    )


def results() -> S.Results:
    return S.Results(
        harness=harness(),
        heldout=heldout(),
        stale=stale(),
        search=search_results(),
        method=method(),
    )


# ---- runs ---------------------------------------------------------------------


def run_ids() -> list[str]:
    return sorted(p.parent.name for p in reports().glob("*/manifest.json"))


def baseline_id() -> str | None:
    data = read_json(reports() / "baseline.json")
    return data["run_id"] if data and data["run_id"] in run_ids() else None


@lru_cache(maxsize=64)
def _load(run_id: str, stamp: float, folder: Path) -> tuple[Data, list[Data]]:
    return report.load(run_id, folder)


def load_run(run_id: str) -> tuple[Data, list[Data]]:
    """Cached until the file changes. A comparison reads two of these."""
    if run_id not in run_ids():
        raise KeyError(f"there is no run {run_id}")
    stamp = (reports() / run_id / "cases.jsonl").stat().st_mtime
    return _load(run_id, stamp, reports())


def changed(manifest: Data) -> str:
    variant = manifest.get("variant", "")
    if variant == "nosearch":
        return "No search (baseline)"
    if variant in mutants.ALL and variant != "agent":
        return f"{variant}: {mutants.ALL[variant].what}"
    if manifest.get("overrides"):
        return f"Settings changed: {json.dumps(manifest['overrides'])}"
    return "Unchanged agent"


@lru_cache(maxsize=256)
def _verdict(
    base: str, other: str, stamps: tuple[float, float], folder: Path
) -> gate.Verdict | None:
    before_manifest, before = load_run(base)
    after_manifest, after = load_run(other)
    try:
        gate.check_comparable(before_manifest, after_manifest, model_comparison=False)
    except gate.Incomparable:
        return None
    return gate.decide(before, after)


def verdict_for(base: str, other: str) -> gate.Verdict | None:
    stamps = tuple((reports() / r / "cases.jsonl").stat().st_mtime for r in (base, other))
    return _verdict(base, other, (stamps[0], stamps[1]), reports())


def run_row(run_id: str) -> S.RunRow:
    manifest, _ = load_run(run_id)
    summary = read_json(reports() / run_id / "summary.json") or {}
    base = baseline_id()
    verdict = verdict_for(base, run_id) if base and base != run_id else None
    # A held-out or no-search run answers different questions, so no gate applies.
    if verdict and verdict.cases == 0:
        verdict = None
    return S.RunRow(
        id=run_id,
        date=manifest["created_at"][:10],
        commit=manifest["git_sha"][:10],
        changed=changed(manifest),
        suite=manifest.get("suite", ""),
        repeats=manifest["repeats"],
        cases=summary.get("cases", 0),
        pass_rate=summary.get("pass_rate"),
        tokens_per_answer=summary.get("tokens_per_answer"),
        verdict=verdict.verdict if verdict else None,
        sentence=gate.sentence(verdict) if verdict else None,
        fake=manifest["is_fake_model"],
        host=manifest.get("host", ""),
        model=manifest.get("model"),
        is_baseline=run_id == base,
    )


def runs(include_fake: bool = False) -> S.Runs:
    rows = [run_row(r) for r in run_ids()]
    rows = [r for r in rows if include_fake or not r.fake]
    rows.sort(key=lambda r: (not r.is_baseline, r.id))
    return S.Runs(baseline=baseline_id(), runs=rows)


def run_detail(run_id: str) -> S.RunDetail:
    _, attempts = load_run(run_id)
    summary = read_json(reports() / run_id / "summary.json") or {}
    cases: dict[str, list[Data]] = {}
    for attempt in attempts:
        cases.setdefault(attempt["case_id"], []).append(attempt)
    rows = []
    for case_id, group in cases.items():
        failed = [
            a.get("failed_family") or ("did not run" if a.get("error") else None) for a in group
        ]
        rows.append(
            S.CaseRow(
                case_id=case_id,
                type=group[0]["type"],
                critical=group[0]["critical"],
                question=group[0]["question"],
                passed=sum(bool(a.get("passed")) for a in group),
                repeats=len(group),
                failed_family=next((f for f in failed if f), None),
            )
        )
    rows.sort(key=lambda r: (r.passed / r.repeats, r.case_id))
    latency = summary.get("latency_ms") or {}
    return S.RunDetail(
        run=run_row(run_id),
        families=[
            S.FamilyRate(family=f, rate=(summary.get("families") or {}).get(f))
            for f in graders.FAMILIES
        ],
        outcomes=summary.get("outcomes", {}),
        p50_ms=latency.get("p50"),
        p95_ms=latency.get("p95"),
        errors=summary.get("infrastructure_errors", 0),
        cases=rows,
    )


def claims(submission: Data | None) -> list[S.Claim]:
    if not submission:
        return []
    return [
        S.Claim(
            text=c["text"],
            citations=[
                S.Citation(title=x["title"], url=safe_url(x["url"]), quotes=x["quotes"])
                for x in c["citations"]
            ],
        )
        for c in submission.get("claims", [])
    ]


def safe_url(url: str) -> str:
    """Links only ever go to the Kubernetes docs or GitHub (plan Part 10)."""
    return url if re.match(r"https://(kubernetes\.io|github\.com)/", url) else ""


def attempt_view(attempt: Data) -> S.Attempt:
    trace = attempt.get("trace") or {}
    submission = trace.get("submission")
    return S.Attempt(
        repeat=attempt["repeat"],
        passed=bool(attempt.get("passed")),
        failed_family=attempt.get("failed_family"),
        error=attempt.get("error"),
        outcome=trace.get("outcome", "did not run"),
        answer=trace.get("answer", ""),
        missing=(submission or {}).get("missing", ""),
        claims=claims(submission),
        grades=[S.GradeRow(**g) for g in attempt.get("grades", [])],
        steps=[S.Step(**s) for s in trace.get("steps", [])],
        latency_ms=trace.get("latency_ms", 0),
        tokens=trace.get("input_tokens", 0) + trace.get("output_tokens", 0),
    )


def page_name(path: str) -> str:
    stem = path.removesuffix(".md").removesuffix("/_index").rsplit("/", 1)[-1]
    return stem.replace("-", " ").capitalize()


def gold_source(gold: Data) -> S.Source:
    from recall.corpus.ingest import page_url

    anchor = "" if gold["anchor"] == "_intro" else f"#{gold['anchor']}"
    title = page_name(gold["path"]) + (f" › {gold['anchor'].replace('-', ' ')}" if anchor else "")
    return S.Source(title=title, url=page_url(gold["path"]) + anchor, quote=gold["quote"])


def case_detail(run_id: str, case_id: str) -> S.CaseDetail:
    _, attempts = load_run(run_id)
    mine = [a for a in attempts if a["case_id"] == case_id]
    if not mine:
        raise KeyError(f"run {run_id} has no case {case_id}")
    base = baseline_id()
    theirs: list[Data] = []
    if base and base != run_id:
        theirs = [a for a in load_run(base)[1] if a["case_id"] == case_id]
    expected = mine[0]["expected"]
    return S.CaseDetail(
        run_id=run_id,
        case_id=case_id,
        type=mine[0]["type"],
        critical=mine[0]["critical"],
        question=mine[0]["question"],
        expected_status=expected["status"],
        expected_facts=expected["facts"],
        gold=[gold_source(g) for g in expected["gold"]],
        attempts=[attempt_view(a) for a in mine],
        baseline_id=base if theirs else None,
        baseline=[attempt_view(a) for a in theirs],
    )


def compare(a: str, b: str) -> S.Comparison:
    for run_id in (a, b):
        load_run(run_id)
    verdict = verdict_for(a, b)
    if verdict is None:
        return S.Comparison(
            a=a,
            b=b,
            verdict="undecided",
            sentence="Could not decide: these runs used different kinds of model.",
            cases=0,
            deltas=[],
            now_failing=[],
            now_passing=[],
            token_ratio=None,
        )
    questions = {x["case_id"]: x["question"] for x in load_run(a)[1]}
    return S.Comparison(
        a=a,
        b=b,
        verdict=verdict.verdict,
        sentence=gate.sentence(verdict),
        cases=verdict.cases,
        deltas=[S.Delta(family=k, change=S.Interval(**v)) for k, v in verdict.deltas.items()],
        now_failing=[S.Flip(case_id=c, question=questions[c]) for c in verdict.flipped_fail],
        now_passing=[S.Flip(case_id=c, question=questions[c]) for c in verdict.flipped_pass],
        token_ratio=verdict.token_ratio,
    )


# ---- recalls ------------------------------------------------------------------


def word_diff(old: str, new: str) -> list[S.Segment]:
    a, b = re.findall(r"\S+\s*", old), re.findall(r"\S+\s*", new)
    out: list[S.Segment] = []
    matcher = difflib.SequenceMatcher(
        None, [w.strip() for w in a], [w.strip() for w in b], autojunk=False
    )
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            out.append(S.Segment(op="same", text="".join(b[j1:j2])))
        else:
            if i2 > i1:
                out.append(S.Segment(op="del", text="".join(a[i1:i2])))
            if j2 > j1:
                out.append(S.Segment(op="ins", text="".join(b[j1:j2])))
    return out


_ITEMS = """
SELECT r.*, a.question, a.snapshot_id AS from_snapshot, a.trace_id,
  (SELECT path FROM ledger_quote q WHERE q.answer_id = a.id ORDER BY claim_no LIMIT 1) AS path
FROM recall_item r JOIN ledger_answer a ON a.id = r.answer_id
"""


def _page_title(db: sqlite3.Connection, snapshot: str, path: str) -> str:
    """The page's own title. A file name can be as vague as `intro.md`."""
    found = db.execute(
        "SELECT heading_trail FROM section WHERE snapshot_id = ? AND path = ? LIMIT 1",
        (snapshot, path),
    ).fetchone()
    return str(json.loads(found[0])[0]) if found else page_name(path)


def _row(db: sqlite3.Connection, item: sqlite3.Row) -> S.RecallRow:
    return S.RecallRow(
        id=item["id"],
        question=item["question"],
        verdict=item["verdict"],
        page=_page_title(db, item["from_snapshot"], item["path"] or ""),
        triggers=item["trigger"].split(",") if item["trigger"] else [],
        decision=item["decision"],
        from_as_of=store.snapshot_as_of(db, item["from_snapshot"]),
        to_as_of=store.snapshot_as_of(db, item["to_snapshot"]),
    )


def recalls(db: sqlite3.Connection) -> S.Recalls:
    rows = db.execute(_ITEMS + "WHERE r.verdict != 'still_valid' ORDER BY r.id").fetchall()
    if not rows:
        return S.Recalls(
            reason="No saved answer has been flagged. Run `recall stale check`, or "
            "`recall stale import` to load the measured dev results."
        )
    return S.Recalls(items=[_row(db, r) for r in rows])


def quoted_section(db: sqlite3.Connection, snapshot: str, quote: sqlite3.Row) -> S.Citation:
    """Titled as the section was in that snapshot, so it matches the newer citations."""
    section = store.whole_section(db, snapshot, quote["path"], quote["anchor"])
    fallback = gold_source(dict(quote))
    return S.Citation(
        title=section.title if section else fallback.title,
        url=safe_url(section.url) if section else fallback.url,
        quotes=[quote["quote"]],
    )


def recall_detail(db: sqlite3.Connection, item_id: int) -> S.RecallDetail:
    item = db.execute(_ITEMS + "WHERE r.id = ?", (item_id,)).fetchone()
    if item is None:
        raise KeyError(f"no recall item {item_id}")
    quotes = db.execute(
        "SELECT claim_no, path, anchor, quote FROM ledger_quote WHERE answer_id = ? "
        "ORDER BY claim_no",
        (item["answer_id"],),
    ).fetchall()
    old_answer = db.execute(
        "SELECT answer FROM trace WHERE id = ?", (item["trace_id"],)
    ).fetchone()[0]
    evidence = json.loads(item["evidence"])
    draft = json.loads(item["draft"]) if item["draft"] else None
    new_claims = claims(draft)
    new_answer = " ".join(c.text for c in new_claims)
    if draft and not new_claims:
        new_answer = f"Not in the docs. {draft.get('missing', '')}".strip()
    old_text = "\n".join(q["quote"] for q in quotes)
    new_text = "\n".join(q for e in evidence for q in e["quotes"])
    old_claims = [
        S.Claim(
            text=old_answer,
            citations=[quoted_section(db, item["from_snapshot"], q) for q in quotes],
        )
    ]
    return S.RecallDetail(
        row=_row(db, item),
        why=item["reason"],
        answer=word_diff(old_answer or "", new_answer)
        if draft
        else word_diff(old_answer, old_answer),
        docs=word_diff(old_text, new_text),
        old_claims=old_claims,
        new_claims=new_claims,
        new_sources=[
            S.Source(title=e["title"], url=safe_url(e["url"]), quote=q)
            for e in evidence
            for q in e["quotes"]
        ],
        has_draft=draft is not None,
    )


# ---- saved answers ------------------------------------------------------------


def saved(as_of: dict[str, str], limit: int = 40) -> S.Saved:
    """Real answers from the baseline run, offered where live asking is not possible."""
    run_id = baseline_id()
    if run_id is None:
        return S.Saved(reason="No saved run yet.")
    manifest, attempts = load_run(run_id)
    answers = []
    for attempt in attempts:
        if attempt["repeat"] != 1 or attempt.get("error") or attempt["type"] == "hostile":
            continue
        trace = attempt["trace"]
        submission = trace.get("submission") or {}
        answers.append(
            S.SavedAnswer(
                id=attempt["case_id"],
                question=attempt["question"],
                saved_on=manifest["created_at"][:10],
                model=manifest["model"] or "",
                snapshot=trace["snapshot"],
                as_of=as_of.get(trace["snapshot"], trace["snapshot"]),
                outcome=trace["outcome"],
                answer=trace["answer"],
                missing=submission.get("missing", ""),
                claims=claims(submission),
                searches=trace["tools_tried"].count("search_docs"),
                opened=trace["tools_tried"].count("open_section"),
                seconds=round(trace["latency_ms"] / 1000, 1),
                searched_for=trace["searched"],
            )
        )
    return S.Saved(answers=answers[:limit])


# ---- review -------------------------------------------------------------------


def review_queue(db: sqlite3.Connection, split: str) -> S.ReviewQueue:
    which: C.Split = "heldout" if split == "heldout" else "dev"

    def sources(label: str, snapshot: str, gold: list[C.Gold]) -> list[S.ReviewSource]:
        out = []
        for path, anchor in dict.fromkeys((g.path, g.anchor) for g in gold):
            section = store.whole_section(db, snapshot, path, anchor)
            if section:
                out.append(
                    S.ReviewSource(
                        label=f"{label}{store.snapshot_as_of(db, snapshot)}",
                        title=section.title,
                        url=section.url,
                        text=section.body,
                        quotes=[g.quote for g in gold if (g.path, g.anchor) == (path, anchor)],
                    )
                )
        return out

    items = [
        S.ReviewItem(
            id=c.id,
            kind="question",
            split=c.split,
            type=c.type,
            question=c.question,
            facts=[f.text for f in c.facts],
            expected=" or ".join(c.expect_status),
            sources=sources("", c.snapshot, c.gold),
            status=c.review.status,
            by=c.review.by,
            at=c.review.at,
        )
        for c in C.load_cases(which, "review")
    ]
    items += [
        S.ReviewItem(
            id=p.id,
            kind="pair",
            split=p.split,
            type=p.status,
            question=p.question,
            facts=[
                f"Old answer: {p.old.answer}",
                f"New answer: {p.new.answer or '(not documented)'}",
            ],
            expected=p.status,
            sources=sources("Then, ", p.from_snapshot, p.old.gold)
            + sources("Now, ", p.to_snapshot, p.new.gold),
            status=p.review.status,
            by=p.review.by,
            at=p.review.at,
        )
        for p in C.load_pairs(which, "review")
    ]
    return S.ReviewQueue(
        split=which,
        done=sum(i.status != "unreviewed" for i in items),
        total=len(items),
        items=items,
    )


def judge_queue() -> S.JudgeQueue:
    items = [
        S.JudgeItem(
            id=i["id"],
            question=i["question"],
            claim=i["claim"],
            quotes=i["quotes"],
            human=i["human"],
            judge=i["judge"] if i["human"] else None,
        )
        for i in calibrate.load_items()
    ]
    return S.JudgeQueue(done=sum(bool(i.human) for i in items), total=len(items), items=items)
