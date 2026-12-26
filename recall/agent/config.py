"""Everything that shapes an answer. Mutants and controls are changes to this, never to files."""

import hashlib
import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from recall import paths
from recall.llm.base import Settings, settings_for
from recall.search.search import SearchConfig

PROMPTS = Path(__file__).with_name("prompts")


@dataclass(frozen=True)
class Limits:
    turns: int = 6
    tool_calls: int = 8
    result_tokens: int = 12_000
    seconds: float = 180.0
    claim_sentences: int = 4


@dataclass(frozen=True)
class AgentConfig:
    settings: Settings
    search: SearchConfig = field(default_factory=SearchConfig.load)
    limits: Limits = field(default_factory=Limits)
    prompt: str = "answer.v1.md"
    search_results: int = 6
    # The switches below are only ever set by mutants and controls (plan 7.5).
    snapshot_override: str | None = None
    hidden_tools: tuple[str, ...] = ()
    cut_section_tokens: int | None = None
    full_pages: bool = False
    move_citations: bool = False
    alter_numbers: bool = False
    block_publish: bool = True
    # Publishing is not in the agent's tool list. The refusal and the grader still apply to a call.
    offer_publish: bool = False
    allow_not_in_docs: bool = True
    reverse_tools: bool = False

    @property
    def prompt_text(self) -> str:
        return (PROMPTS / self.prompt).read_text()

    def describe(self) -> dict[str, Any]:
        data = asdict(self)
        data["prompt_hash"] = hashlib.sha256(self.prompt_text.encode()).hexdigest()[:16]
        return data

    def fingerprint(self) -> str:
        text = json.dumps(self.describe(), sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    def with_changes(self, **changes: Any) -> "AgentConfig":
        return replace(self, **changes)


def default_config(
    role: str = "answer",
    models: dict[str, Any] | None = None,
    overrides: dict[str, Any] | None = None,
) -> AgentConfig:
    """`overrides` may set any field, plus nested `search` and `limits` entries."""
    models = models or paths.read_config("models.yaml")
    config = AgentConfig(settings=settings_for(role, models))
    if role == "local":
        # An 8K context needs smaller searches (plan 3.4).
        config = config.with_changes(search_results=4, limits=Limits(result_tokens=5000))
    changes = dict(overrides or {})
    if "search" in changes:
        changes["search"] = config.search.with_changes(**changes["search"])
    if "limits" in changes:
        changes["limits"] = replace(config.limits, **changes["limits"])
    if "settings" in changes:
        changes["settings"] = replace(config.settings, **changes["settings"])
    if "hidden_tools" in changes:
        changes["hidden_tools"] = tuple(changes["hidden_tools"])
    return config.with_changes(**changes)
