"""The outdated-answer evaluation end to end with the scripted model on the mini corpus."""

import json
from pathlib import Path

from recall import paths
from recall.db import store
from recall.evals.cases import Pair
from recall.jobs import worker
from recall.jobs.hosts import FakeHost
from recall.jobs.work import Context
from recall.llm.base import Reply, Request
from recall.llm.scripted import ScriptedAgent
from recall.search.search import Searcher
from recall.stale import evaluate


class Judge(ScriptedAgent):
    def chat(self, request: Request) -> Reply:
        if request.schema and "verdict" in request.schema["properties"]:
            body = {"verdict": "outdated", "section": 0, "sentences": [], "reason": "scripted"}
            return Reply(content=json.dumps(body))
        if request.schema and "same" in request.schema["properties"]:
            return Reply(content=json.dumps({"same": True, "reason": "scripted"}))
        return super().chat(request)


def pair(searcher: Searcher, number: int, status: str) -> Pair:
    section = store.snapshot_sections(searcher.db, "S0")[number * 7]
    quote = {"path": section.path, "anchor": section.anchor, "quote": section.sentences[0]}
    side = {"answer": section.sentences[0], "facts": [], "gold": [quote]}
    return Pair.model_validate(
        {"id": f"st-{number}", "split": "dev", "from": "S0", "to": "S3", "change": "rewrite",
         "question": section.sentences[0], "old": side, "new": side, "status": status,
         "origin": {"drafted_by": "test"}}
    )  # fmt: skip


def test_every_method_gets_a_score(searcher: Searcher, tmp_path: Path) -> None:
    pairs = [pair(searcher, n, "outdated" if n % 2 else "still_valid") for n in range(1, 7)]
    job = evaluate.build_job("stale-test", pairs)
    models = paths.read_config("models.yaml")
    context = Context(searcher, models, job)
    out = tmp_path / "results.jsonl"
    worker.run_job(job, context, FakeHost(Judge(), models), out)
    summary = evaluate.report(
        context, "dev", "stale-test", pairs, worker.read_results(out),
        {"host": "fake", "per_call_hours": {"answer": 0.001, "judge": 0.001}}, tmp_path,
    )  # fmt: skip
    assert summary["pairs"] == 6 and summary["truly_outdated"] == 3 and not summary["not_run"]
    assert set(summary["methods"]) == set(evaluate.METHODS)
    assert summary["methods"]["B1_page_changed"]["per_1000_answers"]["model_calls"] == 0
    assert summary["methods"]["B3_ask_again"]["per_1000_answers"]["model_calls"] > 0
    assert (tmp_path / "dev" / "items.jsonl").read_text().count("\n") == 6
