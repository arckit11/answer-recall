"""What the routes share: the database, the search models and who may review."""

import os
import sqlite3
import threading
import urllib.error
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from recall import paths
from recall.db import store
from recall.llm.base import LLM, LLMError
from recall.llm.ollama import Ollama
from recall.search.embed import Embedder
from recall.search.search import Searcher, default_searcher

LOOPBACK = {"127.0.0.1", "::1", "testclient"}


class State:
    """Search models load on first use, so pages that only read reports start at once."""

    def __init__(self, searcher: Searcher | None = None, llm: LLM | None = None) -> None:
        self._searcher = searcher
        self._llm = llm
        self._lock = threading.Lock()
        self._local = threading.local()

    @property
    def db_path(self) -> str:
        return str(self._searcher.db_path if self._searcher else paths.db_path())

    def db(self) -> sqlite3.Connection:
        if not hasattr(self._local, "db"):
            self._local.db = store.connect(self.db_path)
        connection: sqlite3.Connection = self._local.db
        return connection

    def searcher(self) -> Searcher:
        with self._lock:
            if self._searcher is None:
                self._searcher = default_searcher()
            return self._searcher

    def embedder(self) -> Embedder:
        return self.searcher().embedder

    def llm(self) -> LLM:
        return self._llm or Ollama()

    def live_problem(self) -> str | None:
        """Why live asking is off, or None if it works."""
        if not self.db().execute("SELECT 1 FROM section LIMIT 1").fetchone():
            return "The docs are not ingested on this machine. Run `recall ingest`."
        if self._llm is not None:
            return None
        model = paths.read_config("models.yaml")["local"]["model"]
        try:
            Ollama(timeout=3).digest(model)
        except (LLMError, urllib.error.URLError):
            return f"Ollama is not running, or {model} is not installed."
        return None


def state(request: Request) -> State:
    found: State = request.app.state.shared
    return found


Shared = Annotated[State, Depends(state)]


def is_demo() -> bool:
    return os.environ.get("RECALL_DEMO") == "1"


def local_reviewer(request: Request) -> None:
    if is_demo():
        raise HTTPException(403, "Review is switched off in the demo.")
    if request.client is None or request.client.host not in LOOPBACK:
        raise HTTPException(403, "Review is only available on this computer.")
