"""Where things live. Every module takes paths from here so tests can point elsewhere."""

import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
DATA = Path(os.environ.get("RECALL_DATA", ROOT / "data"))
DATASETS = ROOT / "datasets"
REPORTS = ROOT / "reports"
MODEL_CACHE = DATA / "models"


def db_path() -> Path:
    return Path(os.environ.get("RECALL_DB", DATA / "recall.db"))


def read_config(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((CONFIG / name).read_text())
    return data
