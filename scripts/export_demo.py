"""Write the public demo's data to web/demo/data/.

Every file is one of the API's own response models, so only the fields those models name can leave
this machine. The output is then scanned for tokens and local paths before it is kept.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from recall import paths
from recall.api.main import create_app

OUT = paths.ROOT / "web" / "demo" / "data"
# These runs are exported whole. Others keep only the traces of cases that changed, or the
# repository would grow by tens of megabytes of near-identical answers.
WHOLE = ("heldout-agent",)
TEXT_LIMIT = 1500
SECRETS = [
    r"KGAT_[A-Za-z0-9]{16,}",
    r"\b(ghp|gho|ghs|hf)_[A-Za-z0-9]{20,}",
    r"\bsk-[A-Za-z0-9_-]{24,}",
    r"/kaggle/(working|input)/",
    r"/tmp/claude",
]


class Unsafe(Exception):
    pass


def forbidden() -> list[str]:
    """Patterns that must not appear, including this machine's own paths and Git email."""
    email = subprocess.run(
        ["git", "config", "user.email"], cwd=paths.ROOT, capture_output=True, text=True
    ).stdout.strip()
    own = [str(paths.ROOT), str(Path.home()), email]
    return SECRETS + [re.escape(x) for x in own if x]


def scan(folder: Path, patterns: list[str]) -> None:
    for path in sorted(folder.rglob("*.json")):
        text = path.read_text()
        for pattern in patterns:
            if re.search(pattern, text):
                # The match itself is not printed, since it may be a secret.
                raise Unsafe(f"{path.relative_to(folder)} matches {pattern!r}")


def trimmed(case: dict[str, Any]) -> dict[str, Any]:
    for attempt in case["attempts"] + case["baseline"]:
        for step in attempt["steps"]:
            for key in ("input", "output"):
                if step[key] and len(step[key]) > TEXT_LIMIT:
                    step[key] = step[key][:TEXT_LIMIT] + " … (shortened for the demo)"
    return case


class Exporter:
    def __init__(self, app: FastAPI, out: Path) -> None:
        self.client = TestClient(app)
        self.out = out

    def get(self, url: str) -> Any:
        response = self.client.get(url)
        response.raise_for_status()
        return response.json()

    def save(self, name: str, data: Any) -> None:
        path = self.out / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")

    def run(self) -> None:
        for name in ("meta", "results", "saved"):
            self.save(name, self.get(f"/api/{name}"))
        runs = self.get("/api/runs")
        self.save("runs", runs)
        base = runs["baseline"]
        for row in runs["runs"]:
            self.one_run(row["id"], base)
        recalls = self.get("/api/recalls")
        self.save("recalls", recalls)
        for item in recalls["items"]:
            self.save(f"recalls/{item['id']}", self.get(f"/api/recalls/{item['id']}"))

    def one_run(self, run_id: str, base: str | None) -> None:
        detail = self.get(f"/api/runs/{run_id}")
        everything = [c["case_id"] for c in detail["cases"]]
        comparison = None
        if base and base != run_id:
            comparison = self.get(f"/api/compare?a={base}&b={run_id}")
        if run_id == base or run_id in WHOLE:
            keep = set(everything)
        else:
            flips = comparison["now_failing"] + comparison["now_passing"] if comparison else []
            keep = {f["case_id"] for f in flips}
        for row in detail["cases"]:
            row["has_detail"] = row["case_id"] in keep
        self.save(f"runs/{run_id}", detail)
        for case_id in sorted(keep):
            case = self.get(f"/api/runs/{run_id}/cases/{case_id}")
            self.save(f"runs/{run_id}/cases/{case_id}", trimmed(case))
        if comparison and base:
            for flip in comparison["now_failing"] + comparison["now_passing"]:
                flip["has_detail"] = flip["case_id"] in keep
            self.save(f"compare/{base}__{run_id}", comparison)


def export(app: FastAPI, out: Path = OUT) -> int:
    """Build in a temporary folder and replace the old data only if the scan passes."""
    with tempfile.TemporaryDirectory() as temporary:
        fresh = Path(temporary) / "data"
        Exporter(app, fresh).run()
        scan(fresh, forbidden())
        shutil.rmtree(out, ignore_errors=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(fresh, out)
    return sum(1 for _ in out.rglob("*.json"))


if __name__ == "__main__":
    os.environ["RECALL_DEMO"] = "1"
    try:
        count = export(create_app())
    except Unsafe as error:
        sys.exit(f"demo export stopped: {error}")
    print(f"wrote {count} files to {OUT.relative_to(paths.ROOT)}")
