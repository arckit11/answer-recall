"""The held-out release job and its report, run on stand-in cases with the scripted model.

The real run is made once, so the path it takes is exercised here first. No held-out file is read.
"""

import json
from pathlib import Path

import pytest

from recall import paths
from recall.evals import experiments, release, reports_cli
from recall.evals.selftest_fake import mini_cases
from recall.jobs import manage, worker
from recall.jobs.hosts import FakeHost
from recall.jobs.work import Context
from recall.llm.base import Reply, Request
from recall.search.search import Searcher
from tests.integration.test_stale_job import Judge, pair


class Plain(Judge):
    """Also answers with no search, badly for one question, as a real model now and then will."""

    def chat(self, request: Request) -> Reply:
        if request.schema and set(request.schema["properties"]) == {"status", "answer"}:
            if request.messages[1]["content"] == mini_cases()[0].question:
                return Reply(content="I am not sure.")
            return Reply(content=json.dumps({"status": "answered", "answer": "Ten seconds."}))
        return super().chat(request)


def test_the_release_job_and_its_report(
    searcher: Searcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pairs = [pair(searcher, n, "outdated" if n % 2 else "still_valid") for n in range(1, 5)]
    monkeypatch.setattr(release, "load_pairs", lambda *a: pairs)
    plan = release.job(mini_cases())
    plan["evidence_hash"] = "abc"
    models = paths.read_config("models.yaml")
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    monkeypatch.setattr(paths, "REPORTS", tmp_path / "reports")
    experiments.spec_path(release.NAME).parent.mkdir(parents=True)
    experiments.spec_path(release.NAME).write_text(json.dumps(plan))
    out = manage.results_path(release.NAME)
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = worker.run_job(plan, Context(searcher, models, plan), FakeHost(Plain(), models), out)

    # What `recall job fetch` leaves behind, with made-up stage times.
    stages = {name: dict(info, seconds=36.0, setup_s=0) for name, info in meta["stages"].items()}
    stages["answer"]["seconds"] = 36_000.0
    jobs = paths.REPORTS / "jobs"
    jobs.mkdir(parents=True)
    record = {"id": "release-1", "name": "release", "git_sha": "s", "stages": stages}
    (jobs / "release-1.json").write_text(json.dumps(record))
    monkeypatch.setattr(reports_cli, "default_searcher", lambda: searcher)

    reports_cli.build(release.NAME)

    for run in (release.AGENT_RUN, release.NOSEARCH_RUN):
        summary = json.loads((paths.REPORTS / run / "summary.json").read_text())
        assert summary["cases"] == len(mini_cases()) and summary["infrastructure_errors"] == 0
    lines = (paths.REPORTS / release.NOSEARCH_RUN / "cases.jsonl").read_text().splitlines()
    outcomes = [json.loads(x)["trace"]["outcome"] for x in lines]
    # More than one stand-in case asks the same question, so count both kinds, not an exact number.
    assert set(outcomes) == {"bad_reply", "answered"}
    compared = json.loads((paths.REPORTS / "heldout" / "comparison.json").read_text())
    assert compared["cases"] == len(mini_cases())
    stale = json.loads((paths.REPORTS / "stale" / "heldout" / "summary.json").read_text())
    assert stale["pairs"] == 4 and not stale["not_run"]
    # A hundred hours of held-out answering must not show up in what a check costs.
    assert stale["per_call_hours"]["answer"] < 0.01
