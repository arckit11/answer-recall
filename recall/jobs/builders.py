"""What each named job contains."""

from collections.abc import Callable

from recall import paths
from recall.db import store
from recall.jobs.work import Data


def cases() -> Data:
    from recall.evals import sample

    db = store.connect()
    items = sample.question_items(db)
    return {
        "purpose": "draft and check test questions",
        # Question items point at sections by row id, so the results only fit this database.
        "layout": store.layout_hash(db),
        "stages": [
            {"name": "draft_question", "role": "draft", "handler": "draft_question",
             "items": items},
            {"name": "check_question", "role": "check", "handler": "check_question",
             "after": "draft_question"},
        ],
    }  # fmt: skip


def pairs() -> Data:
    from recall.evals import sample

    items = sample.pair_items(store.connect())
    return {
        "purpose": "draft and check outdated-answer pairs",
        "stages": [
            {"name": "draft_pair", "role": "draft", "handler": "draft_pair", "items": items},
            {"name": "check_pair", "role": "check", "handler": "check_pair",
             "after": "draft_pair"},
        ],
    }  # fmt: skip


BUILDERS: dict[str, Callable[[], Data]] = {"cases": cases, "pairs": pairs}

# Model calls per item, to project hours before submitting. Later stages get fewer items
# because code rejects some drafts first.
CALLS = {
    "draft_question": 1.1,
    "check_question": 1.5,
    "draft_pair": 1.1,
    "check_pair": 3.5,
}
SURVIVING = 0.8


def projected_hours(job: Data, done: dict[str, int]) -> float:
    """Wall hours on Kaggle's two GPUs, from the measured seconds per call."""
    speed = paths.read_config("speed.yaml")["seconds_per_call"]
    serving = paths.read_config("models.yaml")["serving"]
    total = 0.0
    count: float = 0.0
    for stage in job["stages"]:
        if "items" in stage:
            count = len(stage["items"])
        else:
            count = stage.get("expected_items", count * SURVIVING)
        left = max(count - done.get(stage["name"], 0), 0)
        servers = 2 if serving[stage["role"]]["gpus"] == 1 else 1
        calls = stage.get("calls_per_item", CALLS.get(stage["name"], 1.0))
        total += left * calls * speed[stage["role"]] / servers / 3600
        # install, pull and load for this stage's model
        total += 0.1 if left else 0
    return round(total, 2)
