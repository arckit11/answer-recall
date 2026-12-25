"""Thin wrapper over the `kaggle` CLI. The CLI reads the token itself; we never touch it."""

import json
import re
import subprocess
import sys
from pathlib import Path

CLI = str(Path(sys.executable).with_name("kaggle"))


class KaggleError(RuntimeError):
    pass


def run(*args: str, timeout: int = 300) -> str:
    done = subprocess.run([CLI, *args], capture_output=True, text=True, timeout=timeout)
    if done.returncode != 0:
        raise KaggleError(f"kaggle {' '.join(args)}: {(done.stderr or done.stdout).strip()}")
    return done.stdout


def username() -> str:
    found = re.search(r"username:\s*(\S+)", run("config", "view"))
    if not found:
        raise KaggleError("kaggle config view shows no username")
    return found.group(1)


def parse_hours(value: object) -> float:
    return float(str(value).strip().removesuffix("h"))


def gpu_hours_remaining() -> float:
    rows = json.loads(run("quota", "--format", "json"))
    gpu = next(r for r in rows if r["resource"] == "GPU")
    return parse_hours(gpu["remaining"])


def push(folder: Path, accelerator: str, timeout_seconds: int) -> str:
    out = run(
        "kernels",
        "push",
        "-p",
        str(folder),
        "--accelerator",
        accelerator,
        "--timeout",
        str(timeout_seconds),
    )
    # The CLI exits 0 for some rejected pushes, so the message has to be checked too.
    if "error" in out.lower() or "successfully pushed" not in out.lower():
        raise KaggleError(f"push was not accepted: {out.strip()}")
    return out


def parse_status(output: str) -> str:
    found = re.search(r'has status "(?:\w+\.)?(\w+)"', output)
    if not found:
        raise KaggleError(f"unreadable status: {output.strip()}")
    return found.group(1).lower()


def status(ref: str) -> str:
    return parse_status(run("kernels", "status", ref))


def fetch_output(ref: str, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    run("kernels", "output", ref, "-p", str(folder), "--force", timeout=900)


def create_dataset(folder: Path) -> str:
    """Datasets are private unless `--public` is passed, which this project never does."""
    out = run("datasets", "create", "-p", str(folder), timeout=900)
    if "error" in out.lower():
        raise KaggleError(f"dataset was not accepted: {out.strip()}")
    return out


def dataset_ready(ref: str) -> bool:
    try:
        return run("datasets", "status", ref).strip().lower() == "ready"
    except KaggleError:
        return False  # not visible for a few seconds after it is created
