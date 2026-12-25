"""Submit the speed test, wait for it, and turn the measurements into an hour projection.

uv run python -m recall.jobs.speed run | submit | wait | report
"""

import argparse
import json
import re
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from recall.jobs import kaggle, quota

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "speed"
MARKER = "CONFIG: dict[str, Any] = {}  # injected"


def read_yaml(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((ROOT / "config" / name).read_text())
    return data


def model_specs(speed: dict[str, Any], models: dict[str, Any]) -> list[dict[str, Any]]:
    specs = []
    for entry in speed["models"]:
        roles = [models[name] for name in entry["role"]]
        if len({(r["model"], r["num_ctx"]) for r in roles}) != 1:
            raise ValueError(f"roles {entry['role']} do not share a model and num_ctx")
        specs.append(
            {
                **{k: v for k, v in entry.items() if k != "role"},
                "model": roles[0]["model"],
                "num_ctx": roles[0]["num_ctx"],
                "roles": [{"name": n, "think": models[n]["think"]} for n in entry["role"]],
            }
        )
    return specs


def build_script(config: dict[str, Any]) -> str:
    source = (ROOT / "recall" / "jobs" / "speed_script.py").read_text()
    if source.count(MARKER) != 1:
        raise ValueError("speed_script.py has lost its CONFIG marker")
    # repr, not JSON: the value is pasted into Python source.
    return source.replace(MARKER, f"CONFIG: dict[str, Any] = {config!r}")


def submit() -> dict[str, Any]:
    speed = read_yaml("speed.yaml")
    limits = quota.QuotaConfig.load(ROOT / "config" / "quota.yaml")
    now = datetime.now(UTC)
    job_id = f"speed-{now:%Y%m%d-%H%M%S}"
    slug = f"answer-recall-{job_id}"
    ref = f"{kaggle.username()}/{slug}"
    config = {
        "job_id": job_id,
        "ollama_version": speed["ollama_version"],
        "models": model_specs(speed, read_yaml("models.yaml")),
    }
    hours = float(speed["reserve_hours"])
    quota.reserve(job_id, "speed test", hours, now, limits, kaggle.gpu_hours_remaining())
    folder = Path(tempfile.mkdtemp(prefix="answer-recall-"))
    try:
        (folder / "main.py").write_text(build_script(config))
        metadata = {
            "id": ref,
            "title": slug,
            "code_file": "main.py",
            "language": "python",
            "kernel_type": "script",
            "is_private": True,
            "enable_gpu": True,
            "enable_internet": True,
            "dataset_sources": [],
            "competition_sources": [],
            "kernel_sources": [],
        }
        (folder / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))
        print(kaggle.push(folder, speed["accelerator"], int(hours * 3600)).strip())
    except Exception:
        quota.finish(job_id, datetime.now(UTC), 0.0, limits)
        raise
    finally:
        shutil.rmtree(folder)
    job = {"job_id": job_id, "ref": ref, "submitted_at": now.isoformat()}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "job.json").write_text(json.dumps(job, indent=2) + "\n")
    return job


def wait() -> None:
    job = json.loads((OUT / "job.json").read_text())
    delay = 60.0
    while (state := kaggle.status(job["ref"])) in ("queued", "running", "new_script"):
        print(f"{datetime.now(UTC):%H:%M:%S} {state}", flush=True)
        time.sleep(delay)
        delay = min(delay * 1.5, 600)
    print(f"finished with status {state}", flush=True)
    fetch(job, state)


def fetch(job: dict[str, Any], state: str) -> None:
    limits = quota.QuotaConfig.load(ROOT / "config" / "quota.yaml")
    reserved = next(j for j in quota.load_jobs(limits) if j.id == job["job_id"]).reserved_hours
    with tempfile.TemporaryDirectory() as folder:
        kaggle.fetch_output(job["ref"], Path(folder))
        found = Path(folder) / "speed.json"
        result = json.loads(found.read_text()) if found.exists() else None
    if result is None or result.get("job_id") != job["job_id"]:
        # Nothing to measure from, so keep the whole reservation counted.
        quota.finish(job["job_id"], datetime.now(UTC), reserved, limits)
        raise SystemExit(f"job ended as {state} with no speed.json")
    result["kaggle_status"] = state
    ended = datetime.fromisoformat(result.get("finished_at") or result["updated_at"])
    started = datetime.fromisoformat(result["started_at"])
    quota.finish(job["job_id"], ended, (ended - started).total_seconds() / 3600, limits)
    (OUT / "speed.json").write_text(json.dumps(result, indent=1) + "\n")
    report()


def project(result: dict[str, Any], speed: dict[str, Any]) -> dict[str, Any]:
    """Hours = calls x measured wall seconds per request, shared over the servers that fit."""
    measured: dict[str, dict[str, float]] = {}
    setup = float(result.get("install_s") or 0)
    for model in result["models"]:
        setup += float(model.get("pull_s") or 0) + float(model.get("load_s") or 0)
        servers = speed["gpu_count"] if model.get("one_gpu_server") else 1
        for role, data in model.get("roles", {}).items():
            if "throughput" in data:
                measured[role] = {
                    "seconds_per_request": data["throughput"]["seconds_per_request"],
                    "servers": servers,
                }
    rows = []
    for work in speed["projection"]["work"]:
        missing = [r for r in work["calls"] if r not in measured]
        hours = None
        if not missing:
            seconds = sum(
                n * measured[r]["seconds_per_request"] / measured[r]["servers"]
                for r, n in work["calls"].items()
            )
            hours = round(seconds / 3600, 2)
        rows.append({"work": work["name"], "calls": work["calls"], "gpu_hours": hours})
    complete = all(r["gpu_hours"] is not None for r in rows)
    # A job installs Ollama and loads its own model, so one job pays about a third of the setup.
    overhead = round(speed["projection"]["jobs"] * setup / max(len(result["models"]), 1) / 3600, 2)
    total = round(sum(r["gpu_hours"] for r in rows) + overhead, 2) if complete else None
    return {
        "job_id": result["job_id"],
        "per_role": measured,
        "work": rows,
        "assumed_jobs": speed["projection"]["jobs"],
        "job_setup_gpu_hours": overhead,
        "total_gpu_hours": total,
    }


def summary(result: dict[str, Any], projection: dict[str, Any], speed: dict[str, Any]) -> str:
    gpu_names = ", ".join(g["name"] for g in result.get("gpus", []))
    # `ollama --version` with no server running wraps the number in warnings.
    version = re.search(r"\d+\.\d+\.\d+", result.get("ollama_version", ""))
    lines = [
        "# Speed test",
        "",
        f"Job `{result['job_id']}`, status {result.get('kaggle_status')}, "
        f"started {result['started_at']}. GPUs: {gpu_names}. "
        f"Ollama {version.group(0) if version else 'version not recorded'}.",
        "",
        "Tokens per second are for one request at a time, on the structured-reply prompts. "
        "Seconds per request is batch wall time divided by requests, at the concurrency shown.",
        "",
        "| Model | Role | Model size (GB) | GPU memory used (MiB) | Prompt tok/s | Output tok/s "
        "| Tool calls ok | Structured ok | Concurrency | Batch tokens in / out "
        "| s per request |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    problems = []
    targets = {r: m["prompt_tokens"] for m in speed["models"] for r in m["role"]}
    sizes = []
    for model in result["models"]:
        if "error" in model:
            problems.append(f"- `{model['model']}`: {model['error'].strip().splitlines()[-1]}")
        memory = model.get("memory")
        size = used = "not measured"
        if memory:
            size = f"{memory['size_bytes'] / 1e9:.1f}"
            if memory["size_vram_bytes"] < memory["size_bytes"]:
                size += f" ({memory['size_vram_bytes'] / 1e9:.1f} on GPU)"
            used = " + ".join(str(g["used_mib"]) for g in memory["gpus"] if g["used_mib"])
        for role, data in model.get("roles", {}).items():
            tools, structured = data.get("tool_calls"), data.get("structured")
            batch = data.get("throughput")
            cells = [f"`{model['model']}`", role, size, used]
            for key in ("prompt_tokens_per_s", "output_tokens_per_s"):
                cells.append(str(structured[key]) if structured else "not measured")
            for check in (tools, structured):
                cells.append(
                    f"{check['attempted'] - len(check['failures'])}/{check['attempted']}"
                    if check
                    else "not measured"
                )
            if batch:
                cells.append(str(batch["concurrency"]))
                cells.append(f"{batch['mean_prompt_tokens']} / {batch['mean_output_tokens']}")
                cells.append(str(batch["seconds_per_request"]))
                sizes.append(f"{role} {batch['mean_prompt_tokens']} (set: {targets[role]})")
            else:
                cells += ["not measured"] * 3
            lines.append("| " + " | ".join(cells) + " |")
            for name in ("tool_calls", "structured"):
                for failure in (data.get(name) or {}).get("failures", []):
                    problems.append(f"- `{model['model']}` {role} {name} {failure}")
    if sizes:
        lines += ["", "Mean batch prompt tokens against the size set: " + ", ".join(sizes) + "."]
    lines += ["", "## Digests", ""]
    lines += [f"- `{m['model']}`: `{m.get('digest', 'not measured')}`" for m in result["models"]]
    lines += ["", "## Projected GPU hours", ""]
    lines += [
        "A projection from the measured speeds and the call counts assumed in `config/speed.yaml`.",
        "",
        "| Work | GPU hours |",
        "|---|---|",
    ]
    for row in projection["work"]:
        lines.append(f"| {row['work']} | {row['gpu_hours'] or 'not projected'} |")
    lines.append(
        f"| Job setup, {projection['assumed_jobs']} jobs | {projection['job_setup_gpu_hours']} |"
    )
    lines.append(f"| **Total** | {projection['total_gpu_hours'] or 'not projected'} |")
    lines += ["", "## Failures", ""]
    lines += problems + [f"- {e.strip().splitlines()[-1]}" for e in result.get("errors", [])]
    if lines[-1] == "":
        lines.append("None.")
    return "\n".join(lines) + "\n"


def report() -> None:
    result = json.loads((OUT / "speed.json").read_text())
    projection = project(result, read_yaml("speed.yaml"))
    (OUT / "projection.json").write_text(json.dumps(projection, indent=2) + "\n")
    text = summary(result, projection, read_yaml("speed.yaml"))
    (OUT / "SUMMARY.md").write_text(text)
    print(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "submit", "wait", "report"])
    command = parser.parse_args().command
    if command in ("run", "submit"):
        print(submit()["ref"])
    if command in ("run", "wait"):
        wait()
    if command == "report":
        report()


if __name__ == "__main__":
    main()
