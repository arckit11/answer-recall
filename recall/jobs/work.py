"""The unit of batch work. A job is a list of stages; a stage is many keyed items for one model."""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from recall.llm.base import LLM, Settings
from recall.search.search import Searcher

Data = dict[str, Any]


@dataclass(frozen=True)
class Item:
    key: str
    data: Data


@dataclass
class Context:
    searcher: Searcher
    models: Data
    job: Data
    # stage name -> item key -> result, including results fetched from earlier jobs
    results: dict[str, dict[str, Data]] = field(default_factory=dict)

    @property
    def db(self) -> sqlite3.Connection:
        return self.searcher.db


@dataclass(frozen=True)
class Handler:
    plan: Callable[[Context, Data], list[Item]]
    run: Callable[[Context, Item, LLM, Settings], Data]


def listed(context: Context, stage: Data) -> list[Item]:
    """The items written into the job when it was submitted."""
    return [Item(i["key"], i) for i in stage["items"]]
