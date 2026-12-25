"""A throwaway copy of the app's data, for the API tests and the browser tests.

Everything is written under one temporary folder, so no test can touch the real reports or mark a
real case reviewed. The answers come from a scripted stand-in and are not results of any model.
"""

import json
from pathlib import Path

from fastapi import FastAPI

from recall import paths
from recall.agent import loop
from recall.agent.config import default_config
from recall.api import deps
from recall.api.main import create_app
from recall.evals import selftest_fake
from recall.ledger.store import save_answer
from recall.llm.scripted import ScriptedAgent
from recall.search.search import Searcher
from recall.stale import correct


def _datasets(folder: Path) -> None:
    cases = [c.model_copy(update={"split": "heldout"}) for c in selftest_fake.mini_cases()]
    (folder / "qa.heldout.jsonl").write_text("".join(c.model_dump_json() + "\n" for c in cases))
    claim = {
        "id": "judge-1",
        "question": "How much data can a ConfigMap store?",
        "claim": "A ConfigMap cannot hold more than 1 MiB.",
        "quotes": ["The data stored in a ConfigMap cannot exceed 1 MiB."],
        "judge": "yes",
        "human": None,
        "by": None,
        "at": None,
    }
    (folder / "judge_calibration.jsonl").write_text(json.dumps(claim) + "\n")


def _recalls(searcher: Searcher) -> None:
    questions = [c.question for c in selftest_fake.mini_cases()][:2]
    agent = default_config("answer")
    with searcher.db as db:
        for question, verdict in zip(questions, ["outdated", "unsure"], strict=True):
            old = loop.answer(question, "S0", ScriptedAgent(), searcher, agent)
            new = loop.answer(question, "S3", ScriptedAgent(), searcher, agent)
            answer_id = save_answer(db, old, searcher.embedder)
            assert answer_id and new["submission"]
            quotes = new["submission"]["claims"][0]["citations"][0]
            evidence = [
                {
                    "path": quotes.get("path", ""),
                    "anchor": quotes.get("anchor", ""),
                    "title": quotes["title"],
                    "url": quotes["url"],
                    "quotes": quotes["quotes"],
                }
            ]
            correct.add_item(
                db,
                answer_id,
                "S3",
                ["section_changed"],
                verdict,
                "A test fixture, not a finding.",
                evidence,
                new["submission"],
            )


def build(folder: Path, web: Path | None = None) -> FastAPI:
    """Point the app at `folder` for the rest of this process and return it."""
    reports, datasets = folder / "reports", folder / "datasets"
    reports.mkdir(parents=True)
    datasets.mkdir()
    paths.REPORTS, paths.DATASETS = reports, datasets
    searcher = selftest_fake.mini_searcher(folder)
    selftest_fake.run("fixture-baseline", searcher, ScriptedAgent(), reports)
    selftest_fake.run("fixture-broken", searcher, ScriptedAgent("wrong_answer"), reports)
    (reports / "baseline.json").write_text(json.dumps({"run_id": "fixture-baseline"}))
    _datasets(datasets)
    _recalls(searcher)
    state = deps.State(searcher=searcher, llm=ScriptedAgent())
    return create_app(state, web or paths.ROOT / "web" / "dist")
