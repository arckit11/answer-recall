"""Run a job's stages and append each result as it finishes, so nothing is lost or repeated.

python -m recall.jobs.worker job.json --out results.jsonl --host kaggle|local
"""

import argparse
import json
import os
import re
import subprocess
import threading
import time
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from recall import paths
from recall.jobs import hosts
from recall.jobs.work import Context, Data, Handler, Item
from recall.llm.base import ContextOverflow
from recall.llm.structured import BadReply
from recall.search.search import SearchConfig, Searcher, default_searcher


def handlers() -> dict[str, Handler]:
    from recall.evals import draft, runner
    from recall.stale import evaluate

    return {**draft.HANDLERS, **runner.HANDLERS, **evaluate.HANDLERS}


def read_results(path: Path | None) -> dict[str, dict[str, Data]]:
    """Successful results only, keyed by stage and item. A later line wins."""
    results: dict[str, dict[str, Data]] = {}
    if path and path.exists():
        for line in path.read_text().splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # a line cut off by a stopped job
            if row.get("ok"):
                results.setdefault(row["stage"], {})[row["key"]] = row["result"]
    return results


class Writer:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        # A killed job can leave half a line; the next row must not be glued onto it.
        if path.exists() and (written := path.read_bytes()) and not written.endswith(b"\n"):
            with path.open("a") as handle:
                handle.write("\n")

    def add(self, row: Data) -> None:
        with self.lock, self.path.open("a") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


Clock = Callable[[], float]


def run_stage(
    context: Context,
    stage: Data,
    handler: Handler,
    items: list[Item],
    served: hosts.Served,
    writer: Writer,
    stats: Data,
    deadline: float,
    now: Clock,
) -> None:
    done = context.results[stage["name"]]
    started = now()
    lock = threading.Lock()

    def count(key: str) -> None:
        with lock:
            stats[key] += 1
            finished = stats["done"] + stats["errors"]
        if key != "skipped" and finished % 20 == 0:
            minutes = (now() - started) / 60
            print(
                f"  {stage['name']}: {finished}/{len(items)} after {minutes:.0f} min, "
                f"{stats['errors']} errors",
                flush=True,
            )

    def one(item: Item) -> None:
        if now() >= deadline:
            count("skipped")
            return
        begun = now()
        row: Data = {"stage": stage["name"], "key": item.key}
        for attempt in (1, 2):  # an infrastructure error is retried once
            try:
                result = handler.run(context, item, served.llm, served.settings)
                row.update(ok=True, result=result)
                break
            except (BadReply, ContextOverflow) as error:
                row.update(ok=True, result={"rejected": f"bad reply: {error}"[:500]})
                break
            except Exception:
                row.update(ok=False, error=traceback.format_exc()[-1500:], attempts=attempt)
        row["seconds"] = round(now() - begun, 2)
        writer.add(row)
        if row["ok"]:
            done[item.key] = row["result"]
        count("done" if row["ok"] else "errors")

    with ThreadPoolExecutor(max_workers=served.workers) as pool:
        list(pool.map(one, items))


def run_job(
    job: Data,
    context: Context,
    host: hosts.Host,
    out: Path,
    registry: dict[str, Handler] | None = None,
    now: Clock = time.monotonic,
) -> Data:
    """Returns what happened. Items past the deadline are left for the next job."""
    registry = registry or handlers()
    deadline = now() + float(job.get("max_hours", 8)) * 3600
    writer = Writer(out)
    report: Data = {"host": host.name, "stages": {}}
    for stage in job["stages"]:
        handler = registry[stage["handler"]]
        done = context.results.setdefault(stage["name"], {})
        items = [i for i in handler.plan(context, stage) if i.key not in done]
        stats: Data = {"planned": len(items), "done": 0, "errors": 0, "skipped": 0}
        report["stages"][stage["name"]] = stats
        print(f"stage {stage['name']}: {len(items)} items", flush=True)
        if not items or now() >= deadline:
            stats["skipped"] = len(items)
            continue
        started = now()
        with host.serve(stage["role"]) as served:
            stats["model"] = served.info
            served.workers = int(stage.get("workers", served.workers))
            stats["setup_s"] = round(now() - started, 1)
            run_stage(context, stage, handler, items, served, writer, stats, deadline, now)
        stats["seconds"] = round(now() - started, 1)
    return report


def plumbing_searcher() -> Searcher:
    """No models at all, for running the job script in tests."""
    from recall.search.embed import HashEmbedder
    from recall.search.rerank import OverlapReranker

    return Searcher(paths.db_path(), HashEmbedder(), OverlapReranker(), SearchConfig.load())


def version_number(printed: str) -> str | None:
    """`ollama --version` also prints warnings when no server is running yet."""
    found = re.findall(r"\d+\.\d+\.\d+", printed)
    return found[-1] if found else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--host", choices=["kaggle", "local", "fake"], default="local")
    args = parser.parse_args()

    job = json.loads(args.job.read_text())
    models = job.get("models") or paths.read_config("models.yaml")
    job["host"] = args.host
    searcher = plumbing_searcher() if args.host == "fake" else default_searcher()
    context = Context(searcher, models, job, read_results(args.prior))
    for stage, rows in read_results(args.out).items():
        context.results.setdefault(stage, {}).update(rows)
    host: hosts.Host
    meta: Data = {"job_id": job.get("id"), "started_at": datetime.now(UTC).isoformat()}
    if args.host == "kaggle":
        host = hosts.KaggleHost(models, args.out.parent / "ollama.log")
        meta["gpus"] = hosts.gpus()
        printed = subprocess.run(["ollama", "--version"], capture_output=True, text=True).stdout
        meta["ollama_version"] = version_number(printed)
    elif args.host == "fake":
        from recall.llm.scripted import ScriptedAgent

        host = hosts.FakeHost(ScriptedAgent(), models)
    else:
        host = hosts.LocalHost(models)
    try:
        meta.update(run_job(job, context, host, args.out))
    except Exception:
        meta["error"] = traceback.format_exc()[-3000:]
        raise
    finally:
        meta["finished_at"] = datetime.now(UTC).isoformat()
        args.out.with_name("meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta["stages"], indent=1))


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    main()
