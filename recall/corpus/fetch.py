"""Get the docs at exact commits with a blobless clone and `git archive`."""

import io
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Any

from recall import paths


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout


def clone(url: str, repo: Path) -> None:
    if not repo.exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        command = ["git", "clone", "--quiet", "--bare", "--filter=blob:none", url, str(repo)]
        subprocess.run(command, check=True)


def export(commit: str, config: dict[str, Any]) -> Path:
    """Unpack one snapshot's folders into data/snapshots/<commit>. The files are data only."""
    target = paths.DATA / "snapshots" / commit
    if (target / ".complete").exists():
        return target
    repo = paths.DATA / "website.git"
    clone(config["repo"], repo)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    wanted = config["page_folders"] + config["support_folders"]
    present = [f for f in wanted if git(repo, "ls-tree", "--name-only", commit, "--", f)]
    archive = git(repo, "archive", "--format=tar", commit, "--", *present)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(target, filter="data")
    (target / ".complete").write_text(commit + "\n")
    return target
