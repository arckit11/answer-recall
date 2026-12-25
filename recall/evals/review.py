"""A person's decisions on test cases. This is the only code that writes "reviewed"."""

import json
from datetime import UTC, datetime
from pathlib import Path

from recall import paths
from recall.evals import calibrate
from recall.evals import cases as C

STATUS: dict[str, str] = {
    "accept": "reviewed",
    "edit": "reviewed",
    "reject": "rejected",
    "unsure": "unsure",
}


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def apply(
    item_id: str,
    action: str,
    by: str,
    question: str | None = None,
    facts: list[str] | None = None,
    root: Path | None = None,
) -> C.Review:
    """Save one click on the review screen to the file the item came from."""
    if not by.strip():
        raise ValueError("a reviewer's name is needed")
    root = root or paths.DATASETS
    review = C.Review.model_validate({"status": STATUS[action], "by": by.strip(), "at": now()})
    for name in ["qa.dev.jsonl", "critical.jsonl", "qa.heldout.jsonl", *C.PAIR_FILES.values()]:
        path = root / name
        lines = path.read_text().splitlines() if path.exists() else []
        for index, line in enumerate(lines):
            raw = json.loads(line)
            if raw["id"] != item_id:
                continue
            raw["review"] = review.model_dump()
            if action == "edit":
                if question:
                    raw["question"] = question.strip()
                if facts is not None:
                    _edit_facts(raw, facts)
            model = C.Pair if name.startswith("stale") else C.Case
            model.model_validate(raw)
            lines[index] = json.dumps(raw, ensure_ascii=False)
            temporary = path.with_suffix(".tmp")
            temporary.write_text("".join(x + "\n" for x in lines))
            temporary.replace(path)
            return review
    raise KeyError(f"no case {item_id}")


def _edit_facts(raw: dict[str, object], texts: list[str]) -> None:
    """Only the wording of facts changes here. Patterns and quotes stay as checked."""
    facts = raw.get("facts")
    if not isinstance(facts, list) or len(facts) != len(texts):
        raise ValueError("edit each fact's wording; facts cannot be added or removed here")
    for fact, text in zip(facts, texts, strict=True):
        fact["text"] = text.strip()


def label_claim(item_id: str, label: str, by: str, root: Path | None = None) -> str:
    """Save a person's verdict on one claim and only then reveal the judge's."""
    if not by.strip():
        raise ValueError("a reviewer's name is needed")
    items = calibrate.load_items(root)
    for item in items:
        if item["id"] == item_id:
            item.update(human=label, by=by.strip(), at=now())
            calibrate.save_items(items, root)
            return str(item["judge"])
    raise KeyError(f"no judged claim {item_id}")
