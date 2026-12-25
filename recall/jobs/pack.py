"""Pack the code at the current commit, the SQLite file and the job list into one upload."""

import io
import json
import sqlite3
import subprocess
import tarfile
from pathlib import Path

from recall import paths
from recall.jobs.work import Data

# What the job runs or reads. Uncommitted changes here would make its results unrepeatable.
TRACKED = ["recall", "config", "datasets", "pyproject.toml", "uv.lock"]


class DirtyTree(Exception):
    pass


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(paths.ROOT), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def commit_sha() -> str:
    return git("rev-parse", "HEAD")


def require_clean() -> None:
    changed = git("status", "--porcelain", "--", *TRACKED)
    if changed:
        raise DirtyTree(f"commit these before submitting a job:\n{changed}")


def copy_database(target: Path) -> None:
    """A consistent copy, without whatever this machine has recorded about its own runs."""
    source = sqlite3.connect(paths.db_path())
    copy = sqlite3.connect(target)
    source.backup(copy)
    source.close()
    copy.execute("PRAGMA journal_mode=DELETE")
    copy.close()


def bundle(job: Data, prior: Path | None, folder: Path) -> Path:
    """Writes bundle.bin. The name is not an archive's, so Kaggle leaves it packed."""
    archive = subprocess.run(
        ["git", "-C", str(paths.ROOT), "archive", "--format=tar", "HEAD"],
        capture_output=True,
        check=True,
    ).stdout
    database = folder / "recall.db"
    copy_database(database)
    target = folder / "bundle.bin"
    with tarfile.open(target, "w:gz", compresslevel=6) as out:
        with tarfile.open(fileobj=io.BytesIO(archive)) as committed:
            for member in committed.getmembers():
                if member.name.startswith(("web/", "tests/", "reports/")):
                    continue
                out.addfile(member, committed.extractfile(member) if member.isfile() else None)
        out.add(database, "data/recall.db")
        if prior and prior.exists():
            out.add(prior, "prior.jsonl")
        data = json.dumps(job).encode()
        info = tarfile.TarInfo("job.json")
        info.size = len(data)
        out.addfile(info, io.BytesIO(data))
    database.unlink()
    return target
