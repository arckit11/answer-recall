"""One hash over everything that affects answers. CI compares it with the runs in reports/."""

import hashlib
import json
from pathlib import Path

from recall import paths
from recall.evals.cases import Case

# Prompts of mutants and controls are excluded: changing them does not change real answers.
FILES = [
    "recall/agent/*.py",
    "recall/agent/prompts/answer.v1.md",
    "recall/search/*.py",
    "recall/corpus/*.py",
    "recall/llm/ollama.py",
    "recall/llm/base.py",
    "config/search.yaml",
    "config/corpus.yaml",
]


def evidence_hash(root: Path | None = None) -> str:
    root = root or paths.ROOT
    digest = hashlib.sha256()
    for pattern in FILES:
        for path in sorted(root.glob(pattern)):
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    models = paths.read_config("models.yaml")
    model_settings = {"answer": models["answer"], "ollama": models["ollama_version"]}
    digest.update(json.dumps(model_settings, sort_keys=True).encode())
    return digest.hexdigest()[:16]


def dataset_hash(cases: list[Case]) -> str:
    rows = sorted(json.dumps(c.model_dump(exclude={"review"}), sort_keys=True) for c in cases)
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()[:16]
