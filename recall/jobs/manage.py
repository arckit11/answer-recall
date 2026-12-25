"""Submit a job to Kaggle, wait for it, and bring its results back."""

import json
import shutil
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from recall import paths
from recall.jobs import builders, kaggle, pack, quota
from recall.jobs.work import Data
from recall.jobs.worker import read_results

PREFIX = "answer-recall-"
RUNNING = ("queued", "running", "new_script")
MARKER = "CONFIG: dict[str, Any] = {}  # injected"


def record_path(job_id: str) -> Path:
    return paths.REPORTS / "jobs" / f"{job_id}.json"


def results_path(name: str) -> Path:
    """Every result fetched so far for a job name. A resubmission skips what is in here."""
    return paths.DATA / "results" / f"{name}.jsonl"


def load_record(job_id: str) -> Data:
    data: Data = json.loads(record_path(job_id).read_text())
    return data


def save_record(record: Data) -> None:
    path = record_path(record["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n")


def limits() -> quota.QuotaConfig:
    return quota.QuotaConfig.load(paths.CONFIG / "quota.yaml")


def build_script(job_id: str, ollama_version: str) -> str:
    source = (paths.ROOT / "recall" / "jobs" / "runner_script.py").read_text()
    if source.count(MARKER) != 1:
        raise ValueError("runner_script.py has lost its CONFIG marker")
    config = {"job_id": job_id, "ollama_version": ollama_version}
    return source.replace(MARKER, f"CONFIG: dict[str, Any] = {config!r}")


def submit(name: str, job: Data | None = None, say: Callable[[str], None] = print) -> Data:
    job = job or builders.BUILDERS[name]()
    pack.require_clean()
    models = paths.read_config("models.yaml")
    prior = results_path(name)
    done = {stage: len(rows) for stage, rows in read_results(prior).items()}
    hours = builders.projected_hours(job, done)
    if hours <= 0:
        raise ValueError(f"nothing left to do for {name}")
    now = datetime.now(UTC)
    job_id = f"{name}-{now:%m%d-%H%M%S}"
    max_hours = min(float(models["max_job_hours"]), hours * 1.5 + 0.25)
    job = {**job, "id": job_id, "name": name, "max_hours": max_hours, "models": models}
    quota.reserve(job_id, job["purpose"], hours, now, limits(), kaggle.gpu_hours_remaining())
    say(f"{job_id}: projected {hours:.2f} GPU hours, stops itself after {max_hours:.2f}")
    try:
        record = _upload(job, prior, models)
    except Exception:
        quota.finish(job_id, datetime.now(UTC), 0.0, limits())
        raise
    record.update(submitted_at=now.isoformat(), projected_hours=hours, status="submitted")
    save_record(record)
    return record


def _upload(job: Data, prior: Path, models: Data) -> Data:
    user = kaggle.username()
    slug = PREFIX + job["id"]
    data_slug = PREFIX + "d-" + job["id"]
    dataset, kernel = f"{user}/{data_slug}", f"{user}/{slug}"
    folder = Path(tempfile.mkdtemp(prefix=PREFIX))
    try:
        upload = folder / "data"
        upload.mkdir()
        pack.bundle(job, prior, upload)
        metadata = {"title": data_slug, "id": dataset, "licenses": [{"name": "other"}]}
        (upload / "dataset-metadata.json").write_text(json.dumps(metadata))
        kaggle.create_dataset(upload)
        for _ in range(90):
            if kaggle.dataset_ready(dataset):
                break
            time.sleep(10)
        else:
            raise kaggle.KaggleError(f"dataset {dataset} is not ready after 15 minutes")
        code = folder / "kernel"
        code.mkdir()
        (code / "main.py").write_text(build_script(job["id"], models["ollama_version"]))
        kernel_metadata = {
            "id": kernel,
            "title": slug,
            "code_file": "main.py",
            "language": "python",
            "kernel_type": "script",
            "is_private": True,
            "enable_gpu": True,
            "enable_internet": True,
            "dataset_sources": [dataset],
            "competition_sources": [],
            "kernel_sources": [],
        }
        (code / "kernel-metadata.json").write_text(json.dumps(kernel_metadata, indent=2))
        # Kaggle's own limit is a backstop above the job's deadline.
        kaggle.push(code, models["accelerator"], int((job["max_hours"] + 0.75) * 3600))
    finally:
        shutil.rmtree(folder)
    return {
        "id": job["id"],
        "name": job["name"],
        "purpose": job["purpose"],
        "ref": kernel,
        "dataset": dataset,
        "git_sha": pack.commit_sha(),
        "max_hours": job["max_hours"],
    }


def status(job_id: str) -> str:
    return kaggle.status(load_record(job_id)["ref"])


def wait(job_id: str, say: Callable[[str], None] = print) -> Data:
    """Poll from once a minute, slowing to every ten, then fetch."""
    delay = 60.0
    record = load_record(job_id)
    while True:
        try:
            state = kaggle.status(record["ref"])
        except kaggle.KaggleError as error:  # a passing network fault must not lose the job
            say(str(error))
            state = "running"
        say(f"{datetime.now(UTC):%H:%M:%S} {job_id} {state}")
        if state not in RUNNING:
            return fetch(job_id, state)
        time.sleep(delay)
        delay = min(delay * 1.5, 600)


def merge(name: str, new: Path) -> int:
    """Append rows not already held, so importing twice changes nothing."""
    target = results_path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    have = {(s, k) for s, rows in read_results(target).items() for k in rows}
    added = 0
    with target.open("a") as handle:
        for stage, rows in read_results(new).items():
            for key, result in rows.items():
                if (stage, key) not in have:
                    row = {"stage": stage, "key": key, "ok": True, "result": result}
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    added += 1
    return added


def fetch(job_id: str, state: str | None = None) -> Data:
    record = load_record(job_id)
    state = state or kaggle.status(record["ref"])
    folder = paths.DATA / "jobs" / job_id
    kaggle.fetch_output(record["ref"], folder)
    meta_file = folder / "meta.json"
    meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
    results = folder / "results.jsonl"
    added = merge(record["name"], results) if results.exists() else 0
    errors = 0
    if results.exists():
        errors = sum(1 for x in results.read_text().splitlines() if '"ok": false' in x)
    hours = _charge(record, meta)
    record.update(
        status=state,
        gpu_hours=hours,
        new_results=added,
        infrastructure_errors=errors,
        stages=meta.get("stages"),
        gpus=meta.get("gpus"),
        ollama_version=meta.get("ollama_version"),
        error=meta.get("error"),
        started_at=meta.get("started_at"),
        finished_at=meta.get("finished_at"),
    )
    save_record(record)
    return record


def _charge(record: Data, meta: Data) -> float:
    """Real start and end times where the job reported them, else the whole reservation."""
    job = next(j for j in quota.load_jobs(limits()) if j.id == record["id"])
    if "started_at" not in meta or "finished_at" not in meta:
        hours = job.gpu_hours if job.gpu_hours is not None else job.reserved_hours
    else:
        start = datetime.fromisoformat(meta["started_at"])
        end = datetime.fromisoformat(meta["finished_at"])
        hours = (end - start).total_seconds() / 3600
    quota.finish(record["id"], datetime.now(UTC), hours, limits())
    return round(hours, 3)
