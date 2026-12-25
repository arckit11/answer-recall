"""Jobs end to end with the scripted model: resume, errors, and the job script as Kaggle runs it."""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

from recall import paths
from recall.evals import report, runner
from recall.evals.selftest_fake import mini_cases
from recall.jobs import manage, worker
from recall.jobs.hosts import FakeHost
from recall.jobs.work import Context
from recall.llm.base import LLMError, Reply, Request
from recall.llm.scripted import ScriptedAgent
from recall.search.search import Searcher


class Counting(ScriptedAgent):
    def __init__(self) -> None:
        super().__init__()
        self.questions: list[str] = []

    def chat(self, request: Request) -> Reply:
        if not request.schema and len(request.messages) == 2:
            self.questions.append(request.messages[1]["content"])
        return super().chat(request)


def job(repeats: int = 1) -> tuple[runner.RunSpec, dict[str, object]]:
    cases = mini_cases()
    spec = runner.RunSpec("r1", "agent", tuple(c.id for c in cases), repeats, "mini")
    return spec, runner.build_job([spec], cases, "test")


def test_a_stopped_job_resumes_without_repeating_work(searcher: Searcher, tmp_path: Path) -> None:
    spec, plan = job()
    models = paths.read_config("models.yaml")
    out = tmp_path / "results.jsonl"
    ticks = iter(range(10_000))
    plan["max_hours"] = 12 / 3600  # the clock advances one second per reading
    first = Counting()
    worker.run_job(
        plan, Context(searcher, models, plan), FakeHost(first, models), out,
        now=lambda: float(next(ticks)),
    )  # fmt: skip
    done = len(first.questions)
    assert 0 < done < len(spec.case_ids)

    with out.open("a") as handle:
        handle.write('{"stage": "answer", "key": "cut off')  # killed in mid-write
    plan["max_hours"] = 1
    second = Counting()
    context = Context(searcher, models, plan, worker.read_results(out))
    worker.run_job(plan, context, FakeHost(second, models), out)
    assert done + len(second.questions) == len(spec.case_ids)
    assert len(worker.read_results(out)["answer"]) == len(spec.case_ids)


def test_infrastructure_errors_are_retried_once_and_kept_apart(
    searcher: Searcher, tmp_path: Path
) -> None:
    class Down(ScriptedAgent):
        calls = 0

        def chat(self, request: Request) -> Reply:
            Down.calls += 1
            raise LLMError("/api/chat failed: connection refused")

    spec, plan = job()
    models = paths.read_config("models.yaml")
    out = tmp_path / "results.jsonl"
    worker.run_job(plan, Context(searcher, models, plan), FakeHost(Down(), models), out)
    assert Down.calls == 2 * len(spec.case_ids)
    attempts, _ = report.attempts_for(
        spec.describe(), {c.id: c for c in mini_cases()}, report.read_rows(out)
    )
    assert all("connection refused" in a["error"] for a in attempts)
    assert report.summarise(attempts)["infrastructure_errors"] == len(spec.case_ids)


def test_the_job_script_runs_as_it_would_on_kaggle(mini_db_path: Path, tmp_path: Path) -> None:
    _, plan = job()
    (tmp_path / "job.json").write_text(json.dumps(plan))
    out = tmp_path / "out" / "results.jsonl"
    command = [sys.executable, "-m", "recall.jobs.worker", str(tmp_path / "job.json")]
    subprocess.run(
        [*command, "--out", str(out), "--host", "fake"],
        cwd=paths.ROOT,
        env={**os.environ, "RECALL_DB": str(mini_db_path)},
        check=True,
        capture_output=True,
    )
    results = worker.read_results(out)
    assert len(results["answer"]) == 8 and results["judge"]
    meta = json.loads(out.with_name("meta.json").read_text())
    assert meta["stages"]["answer"]["errors"] == 0 and meta["finished_at"]


def test_the_uploaded_script_is_valid_and_carries_its_job_id() -> None:
    script = manage.build_script("smoke-1", "0.40.26")
    ast.parse(script)
    assert "'job_id': 'smoke-1'" in script
