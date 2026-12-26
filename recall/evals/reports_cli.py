"""Rebuild any report from fetched results. No model is called."""

import json
from typing import Any

from recall import paths
from recall.evals import baseline_nosearch, experiments, release
from recall.evals.cases import Pair
from recall.jobs import manage
from recall.jobs.work import Context
from recall.jobs.worker import read_results
from recall.search.search import default_searcher
from recall.stale import evaluate

Data = dict[str, Any]


def per_call_hours(name: str) -> Data:
    """GPU-session hours per item, from each stage's wall time without its setup.

    Only the outdated-answer stages count: the release job also answers the held-out
    questions, with and without search, and those would skew what a check costs.
    """
    totals: dict[str, list[float]] = {"answer": [0.0, 0.0], "judge": [0.0, 0.0]}
    for record in experiments.job_records(name):
        for stage, info in (record.get("stages") or {}).items():
            if not stage.startswith("stale") or not info.get("done") or "seconds" not in info:
                continue
            kind = "judge" if "judge" in stage else "answer"
            totals[kind][0] += info["seconds"] - info.get("setup_s", 0)
            totals[kind][1] += info["done"]
    return {k: seconds / done / 3600 for k, (seconds, done) in totals.items() if done}


def stale_report(name: str, split: str, run_id: str) -> Data:
    job = json.loads(experiments.spec_path(name).read_text())
    stage = next(s for s in job["stages"] if s["handler"] == "stale_judge")
    pairs = [Pair.model_validate(p) for p in stage["pairs"]]
    results = read_results(manage.results_path(name))
    # The release job names its answer stage after the runner; find it by handler order.
    results["stale_answer"] = results.get("stale_answer") or results.get("answer", {})
    meta = experiments.kaggle_meta(name)
    meta["per_call_hours"] = per_call_hours(name)
    # Which pairs need a model is worked out again here, by searching. It has to be the same
    # search the job ran, with the real embedder, or the two disagree about what was judged.
    context = Context(default_searcher(), {}, job)
    return evaluate.report(context, split, run_id, pairs, results, meta)


def build(name: str) -> list[str]:
    done = []
    if name == release.NAME:
        for summary in experiments.build_reports(name):
            done.append(summary["run_id"])
        baseline_nosearch.write(release.AGENT_RUN, release.NOSEARCH_RUN, "heldout")
        stale_report(name, "heldout", release.STALE_RUN)
        done.append("stale/heldout")
    elif name.startswith("stale"):
        stale_report(name, "dev", name)
        done.append("stale/dev")
    else:
        done = [s["run_id"] for s in experiments.build_reports(name)]
    return [str(paths.REPORTS / d) for d in done]
