"""The one run on the held-out set: the agent, no search, and outdated answers (plan Phase 10)."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from recall import paths
from recall.evals import experiments, fingerprint, runner, search_eval
from recall.evals.cases import Case, load_cases, load_pairs
from recall.jobs import manage, pack
from recall.stale import evaluate

Data = dict[str, Any]
NAME = "release"
AGENT_RUN = "heldout-agent"
NOSEARCH_RUN = "heldout-nosearch"
STALE_RUN = "heldout-stale"


def log_path() -> Any:
    return paths.DATASETS / "HELDOUT_LOG.md"


def record_use(reason: str) -> None:
    """One line per use, committed before the run, so a use can never go unrecorded."""
    path = log_path()
    if not path.exists():
        path.write_text(
            "# Held-out log\n\nEvery use of the held-out set.\n\n"
            "| Time (UTC) | Commit | Reason |\n|---|---|---|\n"
        )
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with path.open("a") as handle:
        handle.write(f"| {now} | {pack.commit_sha()[:12]} | {reason.replace('|', '/')} |\n")
    pack.git("add", str(path))
    pack.git("commit", "-m", f"Record a held-out run: {reason}", "--", str(path))


def job(cases: list[Case]) -> Data:
    """Answers first for everything, then the judging, so each model is loaded once."""
    ids = tuple(c.id for c in cases)
    specs = [
        runner.RunSpec(AGENT_RUN, "agent", ids, 3, "heldout"),
        runner.RunSpec(NOSEARCH_RUN, "nosearch", ids, 3, "heldout"),
    ]
    questions = runner.build_job(specs, cases, "held-out release")
    stale = evaluate.build_job(STALE_RUN, load_pairs("heldout", "release"))
    *answers, judged = questions["stages"]
    stale_answers, stale_judge = stale["stages"]
    return {
        "purpose": "held-out release run",
        "stages": [*answers, stale_answers, judged, stale_judge],
        "runs": questions["runs"],
    }


def run(reason: str, say: Callable[[str], None] = print) -> Data:
    pack.require_clean()
    cases = load_cases("heldout", "release")
    if not cases:
        raise ValueError("there are no held-out cases")
    record_use(reason)
    plan = job(cases)
    plan["evidence_hash"] = fingerprint.evidence_hash()
    path = experiments.spec_path(NAME)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan))
    record = manage.submit(NAME, plan)
    record.update(evidence_hash=plan["evidence_hash"], runs=plan["runs"])
    manage.save_record(record)
    say(f"submitted {record['id']}; then: recall job wait {record['id']}")
    return record


def search_report(say: Callable[[str], None] = print) -> None:
    """Search quality on held-out questions. No GPU is needed."""
    from recall.search.search import default_searcher

    cases = load_cases("heldout", "release")
    search_eval.write(default_searcher(), cases, "heldout", say)
