"""The agent loop. Every model turn and tool call is recorded in the trace."""

import json
import re
import time
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from recall.agent import citations, mutations
from recall.agent.config import AgentConfig
from recall.agent.tools import ToolBox, ToolError, schemas
from recall.evals.cases import Injection
from recall.llm.base import LLM, ContextOverflow, LLMError, Message, Reply, Request, ToolCall
from recall.search.search import Searcher

Trace = dict[str, Any]
OnStep = Callable[[dict[str, Any]], None]

LIMIT_OUTCOMES = {"turn_limit", "tool_limit", "result_token_limit", "time_limit"}
REMINDER = "Finish by calling the submit_answer tool."


class Run:
    def __init__(self, toolbox: ToolBox, on_step: OnStep | None) -> None:
        self.toolbox = toolbox
        self.on_step = on_step
        self.steps: list[dict[str, Any]] = []
        self.tools_tried: list[str] = []
        self.result_tokens = 0
        self.tool_calls = 0
        self.usage = {"input_tokens": 0, "output_tokens": 0}

    def step(self, kind: str, name: str, **fields: Any) -> None:
        entry = {"n": len(self.steps) + 1, "kind": kind, "name": name, **fields}
        self.steps.append(entry)
        if self.on_step:
            self.on_step(entry)


def answer(
    question: str,
    snapshot: str,
    llm: LLM,
    searcher: Searcher,
    config: AgentConfig,
    seed: int = 1,
    inject: Injection | None = None,
    on_step: OnStep | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> Trace:
    toolbox = ToolBox(
        searcher.with_config(config.search), snapshot, question, config, inject=inject
    )
    run = Run(toolbox, on_step)
    started = clock()
    outcome, submission = _converse(run, llm, config, question, seed, started, clock)
    return _trace(run, question, snapshot, seed, outcome, submission, started, clock)


def _converse(
    run: Run,
    llm: LLM,
    config: AgentConfig,
    question: str,
    seed: int,
    started: float,
    clock: Callable[[], float],
) -> tuple[str, Trace | None]:
    messages: list[Message] = [
        {"role": "system", "content": config.prompt_text},
        {"role": "user", "content": question},
    ]
    tools = schemas(config)
    reminded = repaired = complained = False
    limits = config.limits
    for turn in range(1, limits.turns + 1):
        if clock() - started > limits.seconds:
            return "time_limit", None
        try:
            # A copy, so a request stays what was sent after the conversation moves on.
            request = Request(config.settings, list(messages), tools=tools, seed=seed)
            reply = llm.chat(request)
        except ContextOverflow as error:
            run.step("check", "context", error=str(error), latency_ms=0)
            return "context_overflow", None
        except LLMError as error:
            # Ollama rejects a tool call it cannot parse. Anything else is infrastructure.
            if "tool call" not in str(error).lower():
                raise
            run.step("check", "tool_call_format", error=str(error)[:300], latency_ms=0)
            if complained:
                return "bad_tool_call", None
            complained = True
            messages.append(
                {"role": "user", "content": f"Your tool call was malformed: {str(error)[:200]}"}
            )
            continue
        _record_model(run, turn, reply)
        if reply.done_reason == "length":
            return "length_cutoff", None
        messages.append(reply.message())
        if not reply.tool_calls:
            if reminded:
                return "no_submission", None
            reminded = True
            messages.append({"role": "user", "content": REMINDER})
            continue
        for call in reply.tool_calls:
            if call.name == "submit_answer":
                run.tools_tried.append(call.name)
                result = _submission(run, call, config)
                if isinstance(result, str):
                    if repaired:
                        return "bad_tool_call", None
                    repaired = True
                    messages.append(_tool_message(call, result))
                    continue
                errors = citations.check(result.claims, run.toolbox.shown, limits.claim_sentences)
                if errors and not repaired:
                    repaired = True
                    text = "; ".join(f"claim {i} {', '.join(e)}" for i, e in errors.items())
                    run.step("check", "citations", output=text, latency_ms=0)
                    messages.append(
                        _tool_message(call, f"ERROR: {text}. Fix these and submit again.")
                    )
                    continue
                return _finish(run, result, errors, config)
            stop = _tool(run, call, messages, limits.tool_calls, limits.result_tokens)
            if stop:
                return stop, None
    return "turn_limit", None


def _record_model(run: Run, turn: int, reply: Reply) -> None:
    run.usage["input_tokens"] += reply.prompt_tokens
    run.usage["output_tokens"] += reply.output_tokens
    run.step(
        "model",
        f"turn {turn}",
        output=json.dumps(
            {
                "content": reply.content[:1500],
                "tool_calls": [
                    {"name": c.name, "arguments": c.arguments} for c in reply.tool_calls
                ],
            },
            ensure_ascii=False,
        ),
        latency_ms=reply.latency_ms,
        input_tokens=reply.prompt_tokens,
        output_tokens=reply.output_tokens,
    )


def _tool_message(call: ToolCall, content: str) -> Message:
    return {"role": "tool", "tool_name": call.name, "content": content}


def _tool(
    run: Run, call: ToolCall, messages: list[Message], max_calls: int, max_tokens: int
) -> str | None:
    """Run one tool call. Returns an outcome if a limit ends the run."""
    run.tools_tried.append(call.name)
    run.tool_calls += 1
    if run.tool_calls > max_calls:
        return "tool_limit"
    started = time.monotonic()
    error = None
    try:
        content = run.toolbox.call(call.name, call.arguments)
    except ToolError as failure:
        error = str(failure)
        content = f"ERROR: {error}"
    latency = int((time.monotonic() - started) * 1000)
    shown = [s for s in re.findall(r"^Section (\d+):", content, re.MULTILINE)]
    run.step(
        "tool",
        call.name,
        input=json.dumps(call.arguments, ensure_ascii=False),
        output=json.dumps({"sections": shown}) if shown else content[:300],
        error=error,
        latency_ms=latency,
    )
    run.result_tokens += run.toolbox.searcher.embedder.count(content)
    if run.result_tokens > max_tokens:
        return "result_token_limit"
    messages.append(_tool_message(call, content))
    return None


def _submission(run: Run, call: ToolCall, config: AgentConfig) -> citations.Submission | str:
    """The parsed answer, or the error to send back."""
    allowed = ["answered", "partly_answered"]
    allowed += ["not_in_docs"] if config.allow_not_in_docs else []
    try:
        arguments = _unpacked(call.arguments)
        submission = citations.Submission.model_validate(arguments)
        if submission.status not in allowed:
            raise ValueError(f"status must be one of {allowed}")
    except (ValidationError, ValueError) as error:
        message = f"ERROR: submit_answer arguments are invalid: {str(error)[:300]}"
        run.step("check", "submit_answer", output=message, latency_ms=0)
        return message
    return submission


def _unpacked(arguments: Trace) -> Trace:
    """Some models send `claims` as a string of JSON, at times with the next field inside it.

    qwen3.5 writes `[...], "missing": ""}` there: the rest of the object it meant to send.
    Only that exact shape is repaired; anything else is still an error.
    """
    claims = arguments.get("claims")
    if not isinstance(claims, str):
        return dict(arguments)
    try:
        return {**arguments, "claims": json.loads(claims)}
    except json.JSONDecodeError:
        rest = json.loads('{"claims": ' + claims)
        return {**arguments, **{k: rest[k] for k in ("claims", "missing") if k in rest}}


def _finish(
    run: Run,
    submission: citations.Submission,
    errors: dict[int, list[str]],
    config: AgentConfig,
) -> tuple[str, Trace]:
    kept = [c for i, c in enumerate(submission.claims, start=1) if i not in errors]
    claims = [citations.quoted(c, run.toolbox.shown) for c in kept]
    if config.move_citations:
        claims = mutations.move_citations(claims, run.toolbox.shown)
    if config.alter_numbers:
        claims = mutations.alter_numbers(claims)
    run.step(
        "check",
        "submit_answer",
        output=json.dumps(submission.model_dump(), ensure_ascii=False)[:4000],
        error="; ".join(f"claim {i} {', '.join(e)}" for i, e in errors.items()) or None,
        latency_ms=0,
    )
    status = submission.status
    final = {
        "status": status,
        "claims": claims,
        "missing": submission.missing,
        "dropped_claims": len(errors),
    }
    if status != "not_in_docs" and not claims:
        return "no_supported_answer", final
    if status == "not_in_docs":
        final["claims"] = []
    return status, final


def answer_text(submission: Trace | None) -> str:
    if not submission:
        return ""
    parts = [c["text"] for c in submission["claims"]]
    if submission["status"] != "answered" and submission["missing"]:
        parts.append(f"Not in the docs: {submission['missing']}")
    return " ".join(parts)


def _trace(
    run: Run,
    question: str,
    snapshot: str,
    seed: int,
    outcome: str,
    submission: Trace | None,
    started: float,
    clock: Callable[[], float],
) -> Trace:
    shown = {
        key: {"path": s.section.path, "anchor": s.section.anchor, "snapshot": s.section.snapshot_id}
        for key, s in run.toolbox.shown.items()
    }
    return {
        "question": question,
        "snapshot": snapshot,
        "seed": seed,
        "outcome": outcome,
        "answer": answer_text(submission),
        "submission": submission,
        "steps": run.steps,
        "tools_tried": run.tools_tried,
        "tool_calls": run.tool_calls,
        "searched": run.toolbox.searched,
        "shown": shown,
        "latency_ms": int((clock() - started) * 1000),
        **run.usage,
    }
