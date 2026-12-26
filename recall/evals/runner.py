"""Turn cases into job stages: every agent answer first, then all the judging (plan 3.4)."""

from dataclasses import asdict, dataclass, field
from typing import Any

from pydantic import BaseModel

from recall.agent import loop
from recall.agent.config import default_config
from recall.evals import mutants
from recall.evals.cases import Case
from recall.evals.graders.judge import judge, needed
from recall.jobs.work import Context, Data, Handler, Item, listed
from recall.ledger import otel
from recall.llm.base import LLM, ContextOverflow, Settings
from recall.llm.structured import BadReply, ask

# Measured guess for projecting hours only; the real figure is recorded per answer.
CALLS_PER_ANSWER = 2.6


@dataclass(frozen=True)
class RunSpec:
    run_id: str
    variant: str  # a key of mutants.ALL, or "nosearch"
    case_ids: tuple[str, ...]
    repeats: int = 3
    suite: str = "smoke"
    overrides: dict[str, Any] = field(default_factory=dict)

    def describe(self) -> dict[str, Any]:
        return asdict(self)


class Direct(BaseModel):
    status: str
    answer: str


NOSEARCH_SYSTEM = (
    "You answer questions about Kubernetes from your own knowledge. Be brief: one to three "
    "sentences. status is 'answered', or 'not_in_docs' if the Kubernetes documentation does not "
    "say. Reply with JSON only."
)


def items_for(spec: RunSpec, cases: dict[str, Case]) -> list[Data]:
    return [
        {
            "key": f"{spec.run_id}|{case_id}|{repeat}",
            "run": spec.run_id,
            "variant": spec.variant,
            "repeat": repeat,
            "seed": repeat,
            "overrides": spec.overrides,
            "case": cases[case_id].model_dump(),
        }
        for case_id in spec.case_ids
        for repeat in range(1, spec.repeats + 1)
    ]


def build_job(specs: list[RunSpec], cases: list[Case], purpose: str) -> Data:
    """Specs that need their own concurrency or handler get their own answer stage."""
    by_id = {c.id: c for c in cases}
    stages: dict[tuple[str, int | None], Data] = {}
    for spec in specs:
        workers = None if spec.variant == "nosearch" else mutants.ALL[spec.variant].workers
        handler = "nosearch" if spec.variant == "nosearch" else "answer"
        stage = stages.setdefault(
            (handler, workers),
            {
                "name": handler if workers is None else f"{handler}_w{workers}",
                "role": "answer",
                "handler": handler,
                "items": [],
                "calls_per_item": 1.0 if handler == "nosearch" else CALLS_PER_ANSWER,
            }
            | ({"workers": workers} if workers else {}),
        )
        stage["items"] += items_for(spec, by_id)
    answers = list(stages.values())
    total = sum(len(s["items"]) for s in answers)
    judged = {
        "name": "judge",
        "role": "judge",
        "handler": "judge",
        "after": [s["name"] for s in answers],
        "expected_items": int(total * 0.8),
    }
    return {
        "purpose": purpose,
        "stages": [*answers, judged],
        "runs": [s.describe() for s in specs],
    }


def run_answer(context: Context, item: Item, llm: LLM, settings: Settings) -> Data:
    data = item.data
    case = Case(**data["case"])
    overrides = mutants.ALL[data["variant"]].overrides | data.get("overrides", {})
    role = "local" if context.job.get("host") == "local" else "answer"
    config = default_config(role, context.models, overrides).with_changes(settings=settings)
    trace = loop.answer(
        case.question,
        case.snapshot,
        llm,
        context.searcher,
        config,
        seed=data["seed"],
        inject=case.inject,
    )
    otel.export(trace, config.settings.model)
    return {"trace": trace, "config": config.describe(), "config_hash": config.fingerprint()}


def run_nosearch(context: Context, item: Item, llm: LLM, settings: Settings) -> Data:
    """The baseline for measure S4: the same model, with no search."""
    data = item.data
    case = Case(**data["case"])
    try:
        direct, usage = ask(
            llm, settings, NOSEARCH_SYSTEM, case.question, Direct, seed=data["seed"]
        )
    except (BadReply, ContextOverflow):
        # The model's failure, so a wrong answer, not a gap in the measurements.
        direct = Direct(status="bad_reply", answer="")
        usage = {"latency_ms": 0, "input_tokens": 0, "output_tokens": 0}
    trace = {
        "question": case.question,
        "snapshot": case.snapshot,
        "seed": data["seed"],
        "outcome": direct.status,
        "answer": direct.answer,
        "submission": {"status": direct.status, "claims": [], "missing": "", "dropped_claims": 0},
        "steps": [],
        "tools_tried": [],
        "tool_calls": 0,
        "searched": [],
        "shown": {},
        "latency_ms": usage["latency_ms"],
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
    }
    described = {"model": settings.model, "nosearch": True}
    return {"trace": trace, "config": described, "config_hash": "nosearch"}


def plan_judge(context: Context, stage: Data) -> list[Item]:
    items: list[Item] = []
    for name in stage["after"]:
        source = next(s for s in context.job["stages"] if s["name"] == name)
        results = context.results.get(name, {})
        for item in source["items"]:
            result = results.get(item["key"])
            if result and "trace" in result and needed(Case(**item["case"]), result["trace"]):
                items.append(Item(item["key"], {"case": item["case"], "trace": result["trace"]}))
    return items


def run_judge(context: Context, item: Item, llm: LLM, settings: Settings) -> Data:
    return judge(llm, settings, Case(**item.data["case"]), item.data["trace"])


HANDLERS = {
    "answer": Handler(listed, run_answer),
    "nosearch": Handler(listed, run_nosearch),
    "judge": Handler(plan_judge, run_judge),
}
