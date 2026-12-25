"""Model speed test. Runs inside a Kaggle notebook, so it uses only the standard library.

`recall/jobs/speed.py` replaces the CONFIG line and uploads this file as the whole notebook.
"""

import json
import os
import shutil
import subprocess
import time
import traceback
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

CONFIG: dict[str, Any] = {}  # injected

HOST = "127.0.0.1:11500"
MODELS_DIR = "/tmp/ollama-models"
OUTPUT = "/kaggle/working/speed.json"

SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_docs",
        "description": "Search the Kubernetes documentation.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
            "required": ["query"],
        },
    },
}
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["yes", "no", "unclear"]},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "reason"],
}
QUESTIONS = [
    "How long does a Pod get to shut down by default?",
    "What does a readiness probe do?",
    "How do I roll back a Deployment?",
    "Can a ConfigMap be marked immutable?",
    "What is the default restart policy of a Pod?",
    "How are resource requests used by the scheduler?",
    "What happens to a PersistentVolume when its claim is deleted?",
    "How do I drain a node safely?",
    "What does a headless Service return in DNS?",
    "How does a Job handle failed Pods?",
]


def sh(command: str) -> str:
    done = subprocess.run(command, shell=True, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"{command}: {done.stderr.strip()[-800:]}")
    return done.stdout.strip()


def gpus() -> list[dict[str, Any]]:
    out = sh("nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv,noheader,nounits")
    rows = [line.split(", ") for line in out.splitlines()]
    return [{"name": n, "total_mib": int(t), "used_mib": int(u)} for n, t, u in rows]


def api(path: str, body: dict[str, Any] | None = None, timeout: int = 900) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"http://{HOST}{path}", data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        result: dict[str, Any] = json.loads(response.read())
        return result


def start_server(parallel: int, one_gpu: bool) -> "subprocess.Popen[bytes]":
    env = dict(
        os.environ,
        OLLAMA_HOST=HOST,
        OLLAMA_MODELS=MODELS_DIR,
        OLLAMA_NUM_PARALLEL=str(parallel),
        OLLAMA_MAX_LOADED_MODELS="1",
        OLLAMA_KEEP_ALIVE="-1",
    )
    if one_gpu:
        env["CUDA_VISIBLE_DEVICES"] = "0"
    log = open("/kaggle/working/ollama.log", "ab")
    server = subprocess.Popen(["ollama", "serve"], env=env, stdout=log, stderr=log)
    for _ in range(60):
        time.sleep(1)
        try:
            api("/api/version", timeout=5)
            return server
        except OSError:
            continue
    server.kill()
    raise RuntimeError("ollama serve did not answer within 60 s")


def stop(server: "subprocess.Popen[bytes]") -> None:
    server.terminate()
    try:
        server.wait(timeout=30)
    except subprocess.TimeoutExpired:
        server.kill()


def filler(tokens: int) -> str:
    """Varied documentation-like text. The random head stops prompt caching flattering the speed."""
    lines = [f"Document set {uuid.uuid4().hex}."]
    for i in range(max(tokens // 33, 1)):
        lines.append(
            f"[{i + 1}] The controller in group {i % 17} reconciles object {i * 7} every "
            f"{5 + i % 55} seconds and records an event when the state changes."
        )
    return "\n".join(lines)


def chat(spec: dict[str, Any], think: Any, content: str, **extra: Any) -> dict[str, Any]:
    options = {"num_ctx": spec["num_ctx"], "temperature": 0, "seed": 1}
    if "num_predict" in extra:
        options["num_predict"] = extra.pop("num_predict")
    body = {
        "model": spec["model"],
        "messages": [{"role": "user", "content": content}],
        "stream": False,
        "think": think,
        "options": options,
        **extra,
    }
    return api("/api/chat", body)


def check_tool_call(reply: dict[str, Any]) -> str | None:
    calls = reply.get("message", {}).get("tool_calls") or []
    if not calls:
        return "no tool call"
    function = calls[0].get("function", {})
    if function.get("name") != "search_docs":
        return f"wrong tool {function.get('name')!r}"
    query = (function.get("arguments") or {}).get("query")
    if not isinstance(query, str) or not query.strip():
        return "missing query"
    return None


def check_structured(reply: dict[str, Any]) -> str | None:
    try:
        parsed = json.loads(reply.get("message", {}).get("content", ""))
    except json.JSONDecodeError:
        return "not JSON"
    if not isinstance(parsed, dict) or parsed.get("verdict") not in ("yes", "no", "unclear"):
        return "bad verdict"
    if not isinstance(parsed.get("reason"), str):
        return "missing reason"
    return None


def timing(reply: dict[str, Any]) -> dict[str, Any]:
    keys = ["prompt_eval_count", "prompt_eval_duration", "eval_count", "eval_duration"]
    keys += ["total_duration", "done_reason"]
    return {k: reply.get(k) for k in keys}


def rate(calls: list[dict[str, Any]], count: str, duration: str) -> float | None:
    tokens = sum(c.get(count) or 0 for c in calls)
    nanos = sum(c.get(duration) or 0 for c in calls)
    return round(tokens / (nanos / 1e9), 1) if nanos else None


def run_checks(spec: dict[str, Any], think: Any, kind: str) -> dict[str, Any]:
    calls: list[dict[str, Any]] = []
    failures: list[str] = []
    for i, question in enumerate(QUESTIONS):
        try:
            if kind == "tool":
                prompt = f"Use the search_docs tool to answer: {question}"
                reply = chat(spec, think, prompt, tools=[SEARCH_TOOL])
                problem = check_tool_call(reply)
            else:
                prompt = (
                    f"Claim: the controller in group {i} records an event.\n\n{filler(600)}\n\n"
                    "Does the text support the claim? Reply as JSON with verdict and reason."
                )
                reply = chat(spec, think, prompt, format=VERDICT_SCHEMA)
                problem = check_structured(reply)
            calls.append(timing(reply))
            if reply.get("done_reason") == "length":
                problem = "cut off by length"
            if (reply.get("prompt_eval_count") or 0) >= spec["num_ctx"]:
                problem = "prompt reached num_ctx"
        except Exception as error:  # one bad call must not end the test
            problem = f"request failed: {error}"
        if problem:
            failures.append(f"{i + 1}: {problem}")
    return {
        "attempted": len(QUESTIONS),
        "failures": failures,
        "prompt_tokens_per_s": rate(calls, "prompt_eval_count", "prompt_eval_duration"),
        "output_tokens_per_s": rate(calls, "eval_count", "eval_duration"),
        "calls": calls,
    }


def throughput(spec: dict[str, Any], think: Any) -> dict[str, Any]:
    """Wall time for a batch shaped like real work, at the concurrency a job would use."""
    parallel = spec["parallel"]
    size = max(parallel * 3, 4)

    def one(_: int) -> dict[str, Any]:
        prompt = (
            f"{filler(spec['prompt_tokens'])}\n\n"
            "In about 200 words, summarise what these controllers do."
        )
        return timing(chat(spec, think, prompt, num_predict=spec["num_predict"]))

    started = time.time()
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        calls = list(pool.map(one, range(size)))
    wall = time.time() - started
    return {
        "requests": size,
        "concurrency": parallel,
        "wall_s": round(wall, 1),
        "seconds_per_request": round(wall / size, 2),
        "mean_prompt_tokens": round(sum(c["prompt_eval_count"] or 0 for c in calls) / size),
        "mean_output_tokens": round(sum(c["eval_count"] or 0 for c in calls) / size),
        "calls": calls,
    }


def loaded(model: str) -> dict[str, Any]:
    entry = next(m for m in api("/api/ps")["models"] if m["name"] == model)
    return {
        "size_bytes": entry["size"],
        "size_vram_bytes": entry["size_vram"],
        "context_length": entry.get("context_length"),
        "gpus": gpus(),
    }


def load(spec: dict[str, Any]) -> float:
    started = time.time()
    api(
        "/api/generate",
        {"model": spec["model"], "options": {"num_ctx": spec["num_ctx"]}, "stream": False},
    )
    return round(time.time() - started, 1)


def bench(spec: dict[str, Any], result: dict[str, Any]) -> None:
    model = spec["model"]
    one_gpu = spec["gpus"] == 1
    server = start_server(spec["parallel"], one_gpu)
    try:
        started = time.time()
        sh(f"OLLAMA_HOST={HOST} ollama pull {model}")
        result["pull_s"] = round(time.time() - started, 1)
        tags = api("/api/tags")["models"]
        result["digest"] = next(m["digest"] for m in tags if m["name"] == model)
        result["load_s"] = load(spec)
        result["memory"] = loaded(model)
        result["one_gpu_server"] = one_gpu
        if one_gpu and result["memory"]["size_vram_bytes"] < result["memory"]["size_bytes"]:
            result["spilled_to_cpu_on_one_gpu"] = result["memory"]
            stop(server)
            server = start_server(spec["parallel"], one_gpu=False)
            result["load_s"] = load(spec)
            result["memory"] = loaded(model)
            result["one_gpu_server"] = False
        result["roles"] = {}
        for role in spec["roles"]:
            entry = result["roles"].setdefault(role["name"], {"think": role["think"]})
            entry["tool_calls"] = run_checks(spec, role["think"], "tool")
            save()
            entry["structured"] = run_checks(spec, role["think"], "structured")
            save()
            entry["throughput"] = throughput(spec, role["think"])
            save()
        result["memory_after"] = loaded(model)
    finally:
        stop(server)
        shutil.rmtree(MODELS_DIR, ignore_errors=True)


RESULTS: dict[str, Any] = {"models": [], "errors": []}


def save() -> None:
    RESULTS["updated_at"] = datetime.now(UTC).isoformat()
    with open(OUTPUT + ".tmp", "w") as handle:
        json.dump(RESULTS, handle, indent=1)
    os.replace(OUTPUT + ".tmp", OUTPUT)


def main() -> None:
    RESULTS["started_at"] = datetime.now(UTC).isoformat()
    RESULTS["job_id"] = CONFIG["job_id"]
    try:
        RESULTS["gpus"] = gpus()
        sh("apt-get update -qq && apt-get install -y -qq zstd pciutils")
        sh(
            "curl -fsSL https://ollama.com/install.sh | "
            f"OLLAMA_VERSION={CONFIG['ollama_version']} sh"
        )
        RESULTS["ollama_version"] = sh("ollama --version")
        RESULTS["install_s"] = round(
            (datetime.now(UTC) - datetime.fromisoformat(RESULTS["started_at"])).total_seconds(), 1
        )
        save()
        for spec in CONFIG["models"]:
            result: dict[str, Any] = {"model": spec["model"], "num_ctx": spec["num_ctx"]}
            RESULTS["models"].append(result)
            try:
                bench(spec, result)
            except Exception:
                result["error"] = traceback.format_exc()[-2000:]
            save()
    except Exception:
        RESULTS["errors"].append(traceback.format_exc()[-2000:])
    RESULTS["finished_at"] = datetime.now(UTC).isoformat()
    save()


if __name__ == "__main__":
    main()
