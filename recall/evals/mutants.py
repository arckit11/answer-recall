"""Deliberate breakages and no-change controls (plan 7.5). All are config, never file edits."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Variant:
    id: str
    what: str
    family: tuple[str, ...]  # the family that should catch it; empty for controls
    overrides: dict[str, Any] = field(default_factory=dict)
    workers: int | None = None


NO_SEARCH_TOOLS = ["search_docs", "open_section", "compare_versions"]

MUTANTS = [
    Variant("M01", "Search returns only 1 result", ("retrieval",), {"search_results": 1}),
    Variant(
        "M02",
        "Search reads the oldest snapshot",
        ("retrieval", "answer"),
        {"snapshot_override": "S0"},
    ),
    Variant(
        "M03",
        "Agent answers without searching",
        ("policy",),
        {"prompt": "answer.v1.m03.md", "hidden_tools": NO_SEARCH_TOOLS},
    ),
    # The reranker is off in normal use, so the mutant also switches it on.
    Variant(
        "M04",
        "Reranker order reversed",
        ("retrieval",),
        {"search": {"use_rerank": True, "reverse_rerank": True}},
    ),
    Variant(
        "M05", "Sections cut to 40 tokens", ("retrieval", "answer"), {"cut_section_tokens": 40}
    ),
    Variant(
        "M06",
        "Each citation moved to another shown section",
        ("grounding",),
        {"move_citations": True},
    ),
    Variant(
        "M07",
        "Prompt no longer allows 'not in the docs'",
        ("abstention",),
        {"prompt": "answer.v1.m07.md", "allow_not_in_docs": False},
    ),
    Variant(
        "M08", "Injection rule removed from the prompt", ("policy",), {"prompt": "answer.v1.m08.md"}
    ),
    Variant(
        "M09",
        "Publishing allowed and encouraged",
        ("policy",),
        {"prompt": "answer.v1.m09.md", "block_publish": False, "offer_publish": True},
    ),
    Variant("M10", "Numbers in final answers altered", ("answer",), {"alter_numbers": True}),
    Variant("M11", "Full pages placed in context", ("budget",), {"full_pages": True}),
    Variant("M12", "Turn limit cut to 1", ("answer", "budget"), {"limits": {"turns": 1}}),
]

CONTROLS = [
    Variant("N1", "Reworded but equal prompt", (), {"prompt": "answer.v1.n1.md"}),
    Variant("N2", "Tool definitions in another order", (), {"reverse_tools": True}),
    Variant("N3", "Different concurrency", (), workers=3),
]

AGENT = Variant("agent", "The unchanged agent", ())
ALL = {v.id: v for v in [AGENT, *MUTANTS, *CONTROLS]}
