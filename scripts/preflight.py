"""Check that this machine can run the build. Prints one table; exit 1 if anything is missing."""

import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import sqlite_vec
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recall.jobs import kaggle  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
SITES = {
    "GitHub": "https://api.github.com",
    "PyPI": "https://pypi.org/simple/pip/",
    "npm": "https://registry.npmjs.org/",
    "Hugging Face": "https://huggingface.co",
    "Kaggle": "https://www.kaggle.com",
}


@dataclass(frozen=True)
class Row:
    check: str
    ok: bool
    detail: str
    fix: str = ""


def command(*args: str, timeout: int = 60, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        args, capture_output=True, text=True, timeout=timeout, env=env, cwd=ROOT, check=True
    )
    return (done.stdout or done.stderr).strip()


def version_tuple(text: str) -> tuple[int, ...]:
    found = re.search(r"(\d+(?:\.\d+)+)", text)
    return tuple(int(part) for part in found.group(1).split(".")) if found else ()


def guarded(check: str, fix: str, run: Callable[[], tuple[bool, str]]) -> Row:
    """A check that crashes is a failed check, with the reason shown."""
    try:
        ok, detail = run()
    except subprocess.CalledProcessError as error:
        lines = (error.stderr or error.stdout or str(error)).strip().splitlines()
        # git prints the cause as "fatal:" and only a summary on the last line.
        cause = next((line for line in lines if line.startswith("fatal:")), None)
        ok, detail = False, cause or (lines[-1] if lines else str(error))
    except Exception as error:
        ok, detail = False, f"{type(error).__name__}: {error}"
    return Row(check, ok, detail, "" if ok else fix)


def tool(name: str, minimum: tuple[int, ...], fix: str) -> Row:
    def run() -> tuple[bool, str]:
        version = version_tuple(command(name, "--version"))
        return version >= minimum, ".".join(map(str, version))

    return guarded(name, fix, run)


def python_312() -> tuple[bool, str]:
    return sys.version_info[:2] == (3, 12), sys.version.split()[0]


def gpu() -> tuple[bool, str]:
    out = command(
        "nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"
    )
    name, total, free = out.splitlines()[0].split(", ")
    return True, f"{name}, {free} free of {total}"


def ollama_api(path: str, body: dict[str, object] | None = None) -> dict[str, object]:
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(OLLAMA + path, data=data, timeout=180) as response:
        result: dict[str, object] = json.loads(response.read())
        return result


def ollama_up() -> tuple[bool, str]:
    return True, f"version {ollama_api('/api/version')['version']}"


def local_model_on_gpu() -> tuple[bool, str]:
    local = yaml.safe_load((ROOT / "config" / "models.yaml").read_text())["local"]
    model, num_ctx = local["model"], local["num_ctx"]
    ollama_api("/api/generate", {"model": model, "options": {"num_ctx": num_ctx}, "stream": False})
    running = ollama_api("/api/ps")["models"]
    assert isinstance(running, list)
    entry = next(m for m in running if m["name"] == model)
    on_gpu = entry["size_vram"] / entry["size"]
    digest = str(entry["digest"])[:12]
    return on_gpu == 1, f"{model} ({digest}): {on_gpu:.0%} on GPU at num_ctx {num_ctx}"


def sqlite_features() -> tuple[bool, str]:
    db = sqlite3.connect(":memory:")
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.execute("CREATE VIRTUAL TABLE t USING fts5(x, tokenize='porter unicode61')")
    vec = db.execute("SELECT vec_version()").fetchone()[0]
    return True, f"SQLite {sqlite3.sqlite_version}, sqlite-vec {vec}, FTS5"


def disk() -> tuple[bool, str]:
    free = shutil.disk_usage(ROOT).free / 1e9
    return free >= 10, f"{free:.0f} GB free (need 10)"


def port_free(port: int) -> tuple[bool, str]:
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False, "in use"
    return True, "free"


def site(url: str) -> tuple[bool, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "preflight"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return True, f"HTTP {response.status}"


def browser() -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as folder:
        shot = str(Path(folder) / "shot.png")
        command("npx", "--yes", "playwright@1.66.1", "screenshot", "about:blank", shot, timeout=180)
    return True, "Chromium launched headless"


def kaggle_token() -> tuple[bool, str]:
    return True, f"accepted; {kaggle.gpu_hours_remaining():.2f} GPU hours left this week"


def no_api_key() -> tuple[bool, str]:
    present = "ANTHROPIC_API_KEY" in os.environ
    return not present, "set (would bill per use)" if present else "unset"


def origin() -> tuple[bool, str]:
    return True, command("git", "remote", "get-url", "origin")


def push_access() -> tuple[bool, str]:
    # No prompts: an unattended build cannot answer one.
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -oBatchMode=yes")
    env.pop("GIT_ASKPASS", None)
    env.pop("SSH_ASKPASS", None)
    try:
        command("git", "rev-parse", "--verify", "HEAD")
    except subprocess.CalledProcessError:
        return False, "not tested: no commit yet"
    command("git", "push", "--dry-run", "origin", "HEAD", env=env)
    return True, "dry run accepted"


def rows() -> list[Row]:
    app = yaml.safe_load((ROOT / "config" / "app.yaml").read_text())
    apt = "sudo apt install -y "
    found = [
        tool("git", (2,), apt + "git"),
        tool("make", (4,), apt + "make"),
        tool("curl", (8,), apt + "curl"),
        tool("node", (22, 22), apt + "nodejs  (22.22 or newer)"),
        tool("npm", (10,), apt + "npm"),
        tool("uv", (0, 8), "curl -LsSf https://astral.sh/uv/install.sh | sh"),
        guarded("Python 3.12", "uv python install 3.12", python_312),
        guarded("GPU", "sudo ubuntu-drivers install, then restart", gpu),
        guarded("Ollama", "curl -fsSL https://ollama.com/install.sh | sh", ollama_up),
        guarded("Local model", "ollama pull qwen3.5:4b; close GPU apps", local_model_on_gpu),
        guarded("SQLite extensions", "use uv's Python: uv python install 3.12", sqlite_features),
        guarded("Disk", "free some space", disk),
        guarded(f"Port {app['api_port']} (API)", "change config/app.yaml",
                lambda: port_free(app["api_port"])),
        guarded(f"Port {app['web_port']} (web)", "change config/app.yaml",
                lambda: port_free(app["web_port"])),
    ]  # fmt: skip
    found += [
        guarded(f"Reach {name}", "check the network", partial(site, url))
        for name, url in SITES.items()
    ]
    found += [
        guarded(
            "Test browser",
            "sudo npx --yes playwright@1.66.1 install-deps chromium; "
            "npx playwright@1.66.1 install chromium",
            browser,
        ),
        guarded("Kaggle token", "save a new token in ~/.kaggle/access_token", kaggle_token),
        guarded("ANTHROPIC_API_KEY", "unset ANTHROPIC_API_KEY", no_api_key),
        guarded("origin remote", "git remote add origin <url>", origin),
        guarded(
            "Push to origin",
            apt + "gh && gh auth login && gh auth setup-git",
            push_access,
        ),
    ]
    return found


def table(found: list[Row]) -> str:
    lines = ["| Check | Status | Detail | Fix |", "|---|---|---|---|"]
    for row in found:
        cells = [row.check, "OK" if row.ok else "MISSING", row.detail, row.fix]
        lines.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    return "\n".join(lines)


def main() -> None:
    found = rows()
    print(table(found))
    missing = sum(not row.ok for row in found)
    print(f"\n{len(found) - missing} OK, {missing} MISSING")
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
