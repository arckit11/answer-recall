"""Where a stage's model runs: the laptop, Kaggle's two GPUs, or a fake for tests."""

import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from recall.llm.base import LLM, LLMError, Settings, settings_for
from recall.llm.ollama import Ollama

MODELS_DIR = "/tmp/ollama-models"
BASE_PORT = 11500


@dataclass
class Served:
    llm: LLM
    settings: Settings
    workers: int
    info: dict[str, Any] = field(default_factory=dict)


class Host(Protocol):
    name: str

    def serve(self, role: str) -> Any: ...


class FakeHost:
    name = "fake"

    def __init__(self, llm: LLM, models: dict[str, Any], workers: int = 1) -> None:
        self.llm, self.models, self.workers = llm, models, workers

    @contextmanager
    def serve(self, role: str) -> Iterator[Served]:
        settings = settings_for(role, self.models)
        yield Served(self.llm, settings, self.workers, {"model": settings.model, "digest": "fake"})


class LocalHost:
    """The already running Ollama on this computer. Every role uses the small local model."""

    name = "local"

    def __init__(self, models: dict[str, Any]) -> None:
        self.models = models

    @contextmanager
    def serve(self, role: str) -> Iterator[Served]:
        settings = settings_for("local", self.models)
        client = Ollama()
        info = {"model": settings.model, "digest": client.digest(settings.model)}
        yield Served(client, settings, 1, info)


def gpus() -> list[dict[str, Any]]:
    out = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=name,memory.total,memory.used",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    rows = [line.split(", ") for line in out.strip().splitlines()]
    return [{"name": n, "total_mib": int(t), "used_mib": int(u)} for n, t, u in rows]


class KaggleHost:
    """One `ollama serve` per GPU for a model that fits one, else one server over both."""

    name = "kaggle"

    def __init__(self, models: dict[str, Any], log: Path) -> None:
        self.models = models
        self.log = log

    def start(self, port: int, parallel: int, gpu: int | None) -> "subprocess.Popen[bytes]":
        env = dict(
            os.environ,
            OLLAMA_HOST=f"127.0.0.1:{port}",
            OLLAMA_MODELS=MODELS_DIR,
            OLLAMA_NUM_PARALLEL=str(parallel),
            OLLAMA_MAX_LOADED_MODELS="1",
            OLLAMA_KEEP_ALIVE="-1",
        )
        if gpu is not None:
            env["CUDA_VISIBLE_DEVICES"] = str(gpu)
        with self.log.open("ab") as log:
            server = subprocess.Popen(["ollama", "serve"], env=env, stdout=log, stderr=log)
        client = Ollama([f"http://127.0.0.1:{port}"], timeout=5)
        for _ in range(60):
            time.sleep(1)
            try:
                client.post(client.hosts[0], "/api/version", None)
                return server
            except LLMError:
                continue
        server.kill()
        raise LLMError("ollama serve did not answer within 60 s")

    @staticmethod
    def stop(servers: list["subprocess.Popen[bytes]"]) -> None:
        for server in servers:
            server.terminate()
        for server in servers:
            try:
                server.wait(timeout=30)
            except subprocess.TimeoutExpired:
                server.kill()

    def load(self, client: Ollama, host: str, settings: Settings) -> dict[str, Any]:
        options = {"num_ctx": settings.num_ctx}
        client.post(host, "/api/generate", {"model": settings.model, "options": options})
        loaded = client.post(host, "/api/ps", None)["models"]
        found: dict[str, Any] = next(m for m in loaded if m["name"] == settings.model)
        return found

    @contextmanager
    def serve(self, role: str) -> Iterator[Served]:
        settings = settings_for(role, self.models)
        serving = self.models["serving"][role]
        count = len(gpus()) if serving["gpus"] == 1 else 1
        parallel = int(serving["parallel"])
        servers: list[subprocess.Popen[bytes]] = []
        try:
            first = self.start(BASE_PORT, parallel, 0 if count > 1 else None)
            servers.append(first)
            subprocess.run(
                ["ollama", "pull", settings.model],
                env=dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{BASE_PORT}"),
                check=True,
                capture_output=True,
            )
            hosts = [f"http://127.0.0.1:{BASE_PORT + i}" for i in range(count)]
            servers += [self.start(BASE_PORT + i, parallel, i) for i in range(1, count)]
            client = Ollama(hosts)
            memory = self.load(client, hosts[0], settings)
            if count > 1 and memory["size_vram"] < memory["size"]:
                # It does not fit one GPU after all, so use one server across both.
                self.stop(servers)
                servers = [self.start(BASE_PORT, parallel, None)]
                hosts, count = hosts[:1], 1
                client = Ollama(hosts)
                memory = self.load(client, hosts[0], settings)
            for host in hosts[1:]:
                self.load(client, host, settings)
            info = {
                "model": settings.model,
                "digest": client.digest(settings.model),
                "size_bytes": memory["size"],
                "size_vram_bytes": memory["size_vram"],
                "servers": count,
                "parallel": parallel,
                "gpus": gpus(),
            }
            yield Served(client, settings, count * parallel, info)
        finally:
            self.stop(servers)

    def forget(self) -> None:
        """Models are large and the next stage needs the disk."""
        shutil.rmtree(MODELS_DIR, ignore_errors=True)
