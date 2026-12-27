"""Start a set of runs, here or on Kaggle, and turn the results into reports."""

import json
import tempfile
from pathlib import Path
from typing import Any

from recall import paths
from recall.evals import fingerprint, report, runner
from recall.evals.cases import Case, load_cases
from recall.jobs import manage, pack, worker
from recall.jobs.work import Context

Data = dict[str, Any]


class MixedCode(Exception):
    pass


def spec_path(name: str) -> Path:
    return paths.DATA / "jobs" / f"{name}.spec.json"


def prepare(name: str, specs: list[runner.RunSpec], cases: list[Case], purpose: str) -> Data:
    """Build the job and remember it, refusing to add results from different agent code."""
    job = runner.build_job(specs, cases, purpose)
    job["evidence_hash"] = fingerprint.evidence_hash()
    path = spec_path(name)
    if path.exists() and manage.results_path(name).exists():
        before = json.loads(path.read_text())["evidence_hash"]
        if before != job["evidence_hash"]:
            raise MixedCode(
                f"{name} already holds results for code {before}, not {job['evidence_hash']}; "
                "use another run id"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(job))
    return job


def submit(name: str, specs: list[runner.RunSpec], cases: list[Case], purpose: str) -> Data:
    pack.require_clean()
    record = manage.submit(name, prepare(name, specs, cases, purpose))
    record["evidence_hash"] = fingerprint.evidence_hash()
    record["runs"] = [s.describe() for s in specs]
    manage.save_record(record)
    return record


def run_here(
    name: str, specs: list[runner.RunSpec], cases: list[Case], backend: str, purpose: str
) -> list[Data]:
    """On this computer: the small local model, or the scripted fake one."""
    from recall.jobs.hosts import FakeHost, LocalHost
    from recall.llm.scripted import ScriptedAgent
    from recall.search.search import default_searcher

    job = prepare(name, specs, cases, purpose)
    job["host"] = backend
    models = paths.read_config("models.yaml")
    host = LocalHost(models) if backend == "local" else FakeHost(ScriptedAgent(), models)
    out = manage.results_path(name)
    with tempfile.TemporaryDirectory():
        context = Context(default_searcher(), models, job, worker.read_results(out))
        meta = worker.run_job(job, context, host, out)
    info = {"host": backend, "git_sha": pack.commit_sha(), "models": _digests(meta.get("stages"))}
    return build_reports(name, info)


def _digests(stages: Data | None) -> Data:
    out: Data = {}
    for stats in (stages or {}).values():
        if model := stats.get("model"):
            out[model["model"]] = model.get("digest")
    return out


def job_records(name: str) -> list[Data]:
    records = [json.loads(p.read_text()) for p in sorted((paths.REPORTS / "jobs").glob("*.json"))]
    # A cancelled job answered nothing, so its commit and code hash must not label a report.
    return [r for r in records if r["name"] == name and r.get("status") != "cancelled"]


def kaggle_meta(name: str) -> Data:
    records = job_records(name)
    digests: Data = {}
    for record in records:
        digests.update(_digests(record.get("stages")))
    return {
        "host": "kaggle",
        "git_sha": records[0]["git_sha"],
        "evidence_hash": records[0].get("evidence_hash"),
        "job_ids": [r["id"] for r in records],
        "models": digests,
        "ollama_version": records[-1].get("ollama_version"),
        "gpus": sorted({g["name"] for r in records for g in r.get("gpus") or []}),
    }


def build_reports(name: str, meta: Data | None = None) -> list[Data]:
    job = json.loads(spec_path(name).read_text())
    meta = meta or kaggle_meta(name)
    meta.setdefault("evidence_hash", job["evidence_hash"])
    rows = report.read_rows(manage.results_path(name))
    # The cases exactly as the job ran them, not as the files may read now.
    cases = {
        item["case"]["id"]: Case(**item["case"])
        for stage in job["stages"]
        for item in stage.get("items", [])
    }
    return [report.write(run, cases, rows, meta) for run in job["runs"]]


def dev_cases() -> list[Case]:
    return load_cases("dev")
