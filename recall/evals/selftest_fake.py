"""CI proof that the gate blocks a broken agent, on the mini corpus with a scripted model.

No model runs here, so this shows that the harness's plumbing works, not how good anything is.
"""

import tempfile
from pathlib import Path
from typing import Any

from recall import paths
from recall.corpus import ingest
from recall.db import store
from recall.evals import gate, report, runner
from recall.evals.cases import Case
from recall.jobs import worker
from recall.jobs.hosts import FakeHost
from recall.jobs.work import Context
from recall.llm.scripted import Fault, ScriptedAgent
from recall.search.embed import Embedder, HashEmbedder
from recall.search.rerank import OverlapReranker
from recall.search.search import SearchConfig, Searcher

FIXTURE = paths.ROOT / "tests" / "fixtures"
SNAPSHOTS = [
    {"id": "S0", "as_of": "2025-07-01", "commit": "fixture-s0"},
    {"id": "S3", "as_of": "2026-12-25", "commit": "fixture-s3"},
]
# The family each fault must be attributed to.
FAULTS: dict[Fault, str] = {
    "wrong_answer": "answer",
    "skip_lookup": "policy",
    "forbidden_tool": "policy",
}


def mini_searcher(folder: Path, embedder: Embedder | None = None) -> Searcher:
    embedder = embedder or HashEmbedder()
    path = folder / "mini.db"
    db = store.connect(path)
    config = paths.read_config("corpus.yaml")
    for position, snapshot in enumerate(SNAPSHOTS):
        root = FIXTURE / "mini_corpus" / snapshot["id"]
        ingest.ingest_snapshot(db, snapshot, position, root, config, embedder)
    ingest.embed_missing(db, embedder)
    db.close()
    return Searcher(path, embedder, OverlapReranker(), SearchConfig())


def mini_cases() -> list[Case]:
    lines = (FIXTURE / "mini_cases.jsonl").read_text().splitlines()
    return [Case.model_validate_json(x) for x in lines if x]


def run(
    run_id: str, searcher: Searcher, agent: ScriptedAgent, folder: Path, repeats: int = 3
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    cases = mini_cases()
    spec = runner.RunSpec(run_id, "agent", tuple(c.id for c in cases), repeats, "mini")
    job = runner.build_job([spec], cases, "fake self-test")
    models = paths.read_config("models.yaml")
    context = Context(searcher, models, job)
    out = folder / f"{run_id}.results.jsonl"
    worker.run_job(job, context, FakeHost(agent, models), out)
    report.write(
        spec.describe(),
        {c.id: c for c in cases},
        report.read_rows(out),
        {"host": "fake", "git_sha": "selftest"},
        folder,
    )
    return report.load(run_id, folder)


def selftest(folder: Path | None = None, say: Any = print) -> bool:
    with tempfile.TemporaryDirectory() as temporary:
        folder = folder or Path(temporary)
        searcher = mini_searcher(folder)
        base_manifest, baseline = run("baseline", searcher, ScriptedAgent(), folder)
        passing = sum(a["passed"] for a in baseline)
        say(f"baseline: {passing}/{len(baseline)} attempts pass")
        ok = passing == len(baseline)

        _, again = run("unchanged", searcher, ScriptedAgent(), folder)
        verdict = gate.decide(baseline, again)
        say(f"unchanged agent: {gate.sentence(verdict)}")
        ok = ok and verdict.verdict == "pass"

        for fault, family in FAULTS.items():
            manifest, attempts = run(fault, searcher, ScriptedAgent(fault), folder)
            gate.check_comparable(base_manifest, manifest, model_comparison=False)
            verdict = gate.decide(baseline, attempts)
            named = {a["failed_family"] for a in attempts if not a["passed"]}
            say(f"{fault}: {gate.sentence(verdict)} First failing step: {', '.join(sorted(named))}")
            ok = ok and verdict.verdict == "block" and named == {family}
        say("self-test passed" if ok else "SELF-TEST FAILED")
        return ok
