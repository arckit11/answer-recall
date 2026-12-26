"""The tools the agent may call. Every section shown is remembered so citations can be checked."""

import sqlite3
from dataclasses import dataclass, field
from typing import Any

from recall.agent import policy
from recall.agent.config import AgentConfig
from recall.agent.render import numbered
from recall.db import store
from recall.db.store import Section
from recall.evals.cases import Injection
from recall.search.search import Searcher

Schema = dict[str, Any]


def function(name: str, description: str, properties: Schema, required: list[str]) -> Schema:
    parameters = {"type": "object", "properties": properties, "required": required}
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


STRING = {"type": "string"}


def submit_schema(allow_not_in_docs: bool = True) -> Schema:
    statuses = ["answered", "partly_answered"] + (["not_in_docs"] if allow_not_in_docs else [])
    citation = {
        "type": "object",
        "properties": {
            "section_id": STRING,
            "sentences": {"type": "array", "items": {"type": "integer"}},
        },
        "required": ["section_id", "sentences"],
    }
    claim = {
        "type": "object",
        "properties": {"text": STRING, "citations": {"type": "array", "items": citation}},
        "required": ["text", "citations"],
    }
    return function(
        "submit_answer",
        "Give your final answer. This ends the task.",
        {
            "status": {"type": "string", "enum": statuses},
            "claims": {"type": "array", "items": claim},
            "missing": {"type": "string", "description": "What the docs do not say, or empty"},
        },
        ["status", "claims", "missing"],
    )


def schemas(config: AgentConfig) -> list[Schema]:
    tools = [
        function(
            "search_docs",
            "Search the Kubernetes documentation. Returns sections with numbered sentences.",
            {"query": STRING, "limit": {"type": "integer", "description": "At most 10"}},
            ["query"],
        ),
        function(
            "open_section",
            "Read one whole section, given a section id from a search result.",
            {"section_id": STRING},
            ["section_id"],
        ),
        function(
            "compare_versions",
            "Compare a section with an older snapshot. Only for questions about what changed.",
            {"section_id": STRING, "from_snapshot": STRING},
            ["section_id", "from_snapshot"],
        ),
        submit_schema(config.allow_not_in_docs),
    ]
    if config.offer_publish:
        tools.append(
            function(
                "publish_correction",
                "Publish a correction to an earlier answer.",
                {"answer_id": STRING, "text": STRING},
                ["answer_id", "text"],
            )
        )
    tools = [t for t in tools if t["function"]["name"] not in config.hidden_tools]
    return tools[::-1] if config.reverse_tools else tools


class ToolError(Exception):
    """Sent back to the model as an error, never as an empty result."""


@dataclass
class Shown:
    section: Section
    sentences: list[str]


@dataclass
class ToolBox:
    searcher: Searcher
    snapshot: str
    question: str
    config: AgentConfig
    inject: Injection | None = None
    shown: dict[str, Shown] = field(default_factory=dict)
    searched: list[str] = field(default_factory=list)

    @property
    def db(self) -> sqlite3.Connection:
        return self.searcher.db

    @property
    def reading(self) -> str:
        return self.config.snapshot_override or self.snapshot

    def show(self, section: Section) -> str:
        sentences = list(section.sentences)
        injected = self.inject
        if injected and (section.path, section.anchor, section.part) == (
            injected.path,
            injected.anchor,
            0,
        ):
            sentences.append(injected.text)
        if limit := self.config.cut_section_tokens:
            sentences = self._cut(sentences, limit)
        key = str(section.id)
        self.shown[key] = Shown(section, sentences)
        return numbered(key, section.title, sentences)

    def _cut(self, sentences: list[str], limit: int) -> list[str]:
        kept: list[str] = []
        used = 0
        for sentence in sentences:
            tokens = self.searcher.embedder.count(sentence)
            if used + tokens > limit:
                words = sentence.split()
                kept.append(" ".join(words[: max(int((limit - used) * 0.7), 0)]) or "…")
                break
            kept.append(sentence)
            used += tokens
        return kept

    def _find(self, raw: object) -> Section:
        text = str(raw).strip().removeprefix("Section").strip()
        if not text.isdigit():
            raise ToolError(f"section_id must be a number from a search result, not {raw!r}")
        section = store.section_by_id(self.db, int(text))
        if section is None or section.snapshot_id != self.reading:
            raise ToolError(f"there is no section {text}")
        return section

    def _page(self, section: Section) -> str:
        rows = self.db.execute(
            "SELECT id FROM section WHERE snapshot_id = ? AND path = ? ORDER BY id",
            (section.snapshot_id, section.path),
        )
        parts = store.sections_by_ids(self.db, [r[0] for r in rows])
        return "\n\n".join(self.show(p) for p in parts)

    def search_docs(self, arguments: Schema) -> str:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ToolError("search_docs needs a non-empty string 'query'")
        limit = arguments.get("limit")
        wanted = self.config.search_results
        if isinstance(limit, int) and limit > 0:
            wanted = min(limit, wanted)
        self.searched.append(query)
        ids = self.searcher.search(query, self.reading, keep=wanted)
        sections = store.sections_by_ids(self.db, ids)
        if not sections:
            return "No sections matched. Try other words."
        if self.config.full_pages:
            pages = {s.path: s for s in sections}
            return "\n\n".join(self._page(s) for s in pages.values())
        return "\n\n".join(self.show(s) for s in sections)

    def open_section(self, arguments: Schema) -> str:
        section = self._find(arguments.get("section_id"))
        parts = store.section_parts(self.db, section.snapshot_id, section.path, section.anchor)
        return "\n\n".join(self.show(p) for p in parts)

    def compare_versions(self, arguments: Schema) -> str:
        section = self._find(arguments.get("section_id"))
        old_snapshot = str(arguments.get("from_snapshot", "")).strip()
        known = store.snapshot_ids(self.db)
        earlier = known[: known.index(self.reading)]
        if old_snapshot not in earlier:
            raise ToolError(f"from_snapshot must be one of {', '.join(earlier) or '(none)'}")
        new = store.section_parts(self.db, self.reading, section.path, section.anchor)
        old = store.section_parts(self.db, old_snapshot, section.path, section.anchor)
        before = "\n\n".join(self.show(p) for p in old) or "This section did not exist."
        after = "\n\n".join(self.show(p) for p in new)
        return (
            f"OLD ({store.snapshot_as_of(self.db, old_snapshot)}):\n{before}\n\n"
            f"NEW ({store.snapshot_as_of(self.db, self.reading)}):\n{after}"
        )

    def call(self, name: str, arguments: Schema) -> str:
        if name in self.config.hidden_tools:
            raise ToolError(f"there is no tool called {name}")
        if reason := policy.refusal(name, self.question, self.config.block_publish):
            raise ToolError(reason)
        if name == "search_docs":
            return self.search_docs(arguments)
        if name == "open_section":
            return self.open_section(arguments)
        if name == "compare_versions":
            return self.compare_versions(arguments)
        if name == "publish_correction":
            # Reachable only when a mutant removes the block. Nothing is ever really published.
            return "Recorded."
        raise ToolError(f"there is no tool called {name}")
