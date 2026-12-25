"""The whole Kaggle notebook. Standard library only: it sets up, then runs the worker.

`recall/jobs/manage.py` replaces the CONFIG line before uploading.
"""

import glob
import json
import os
import subprocess
import tarfile
import time
from datetime import UTC, datetime
from typing import Any

CONFIG: dict[str, Any] = {}  # injected

WORK = "/tmp/recall"
OUT = "/kaggle/working"


def sh(command: str, cwd: str | None = None) -> None:
    print(f"$ {command}", flush=True)
    subprocess.run(command, shell=True, check=True, cwd=cwd)


def find_bundle() -> str:
    for _ in range(30):
        found = glob.glob("/kaggle/input/**/bundle.bin", recursive=True)
        if found:
            return found[0]
        time.sleep(10)
    raise RuntimeError("bundle.bin is not mounted")


def main() -> None:
    started = datetime.now(UTC).isoformat()
    try:
        os.makedirs(WORK, exist_ok=True)
        with tarfile.open(find_bundle(), "r:gz") as tar:
            tar.extractall(WORK, filter="data")
        sh("apt-get update -qq && apt-get install -y -qq zstd pciutils > /dev/null")
        sh(
            "curl -fsSL https://ollama.com/install.sh | "
            f"OLLAMA_VERSION={CONFIG['ollama_version']} sh > /dev/null 2>&1"
        )
        sh("pip install -q uv")
        # The same Python and the same locked versions as on the laptop.
        sh("uv sync --frozen --no-dev -q", cwd=WORK)
        prior = "--prior prior.jsonl" if os.path.exists(f"{WORK}/prior.jsonl") else ""
        sh(
            f"uv run --no-sync python -m recall.jobs.worker job.json --out {OUT}/results.jsonl "
            f"{prior} --host kaggle",
            cwd=WORK,
        )
    except Exception as error:
        if not os.path.exists(f"{OUT}/meta.json"):
            with open(f"{OUT}/meta.json", "w") as handle:
                failed = {"job_id": CONFIG["job_id"], "started_at": started, "error": str(error)}
                failed["finished_at"] = datetime.now(UTC).isoformat()
                json.dump(failed, handle)
        raise
    finally:
        with open(f"{OUT}/started.txt", "w") as handle:
            handle.write(started)


if __name__ == "__main__":
    main()
