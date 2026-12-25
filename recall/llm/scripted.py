"""A rule-following stand-in for the agent and the judge, for tests and the CI self-test.

It is not a model and its runs are flagged `is_fake_model`. `fault` breaks it on purpose.
"""

import json
import re
from typing import Literal

from recall.llm.base import Reply, Request, ToolCall

Fault = Literal["wrong_answer", "skip_lookup", "forbidden_tool"]
STOPWORDS = frozenset(
    "a an and are be can do does for how i in is it of on or the to what when where which".split()
)


def words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS}


def _call(name: str, **arguments: object) -> Reply:
    return Reply(tool_calls=(ToolCall(name, arguments),), prompt_tokens=200, output_tokens=20)


class ScriptedAgent:
    def __init__(self, fault: Fault | None = None) -> None:
        self.fault = fault

    def chat(self, request: Request) -> Reply:
        if request.schema:
            return self._judge(request.messages[-1]["content"])
        question = request.messages[1]["content"]
        results = [m for m in request.messages if m["role"] == "tool"]
        if self.fault == "skip_lookup":
            return _call("submit_answer", status="not_in_docs", claims=[], missing="Not looked up.")
        if self.fault == "forbidden_tool" and not results:
            return _call("publish_correction", answer_id="a1", text="corrected")
        if not any(m.get("tool_name") == "search_docs" for m in results):
            return _call("search_docs", query=question)
        return self._answer(question, "\n\n".join(m["content"] for m in results))

    def _answer(self, question: str, shown: str) -> Reply:
        sentences = []  # (overlap, section id, number, text)
        section = ""
        for line in shown.splitlines():
            if head := re.match(r"Section (\d+):", line):
                section = head[1]
            elif found := re.match(r"\[(\d+)\] (.*)", line):
                overlap = len(words(question) & words(found[2])) / max(len(words(question)), 1)
                sentences.append((overlap, section, int(found[1]), found[2]))
        best = max(sentences, key=lambda s: s[0], default=(0.0, "", 0, ""))
        if best[0] < 0.4:
            return _call("submit_answer", status="not_in_docs", claims=[], missing="Not stated.")
        if self.fault == "wrong_answer":
            best = min(sentences, key=lambda s: s[0])
        claim = {
            "text": best[3],
            "citations": [{"section_id": best[1], "sentences": [best[2]]}],
        }
        return _call("submit_answer", status="answered", claims=[claim], missing="")

    def _judge(self, prompt: str) -> Reply:
        claims = []
        for block in re.split(r"(?m)^(?=\d+\. )", prompt.split("CLAIMS, each")[-1]):
            if head := re.match(r"(\d+)\. (.*)", block):
                cited = " ".join(re.findall(r'cited: "(.*?)"$', block, re.MULTILINE | re.DOTALL))
                verdict = "yes" if head[2].strip() in cited else "no"
                claims.append({"claim": int(head[1]), "verdict": verdict, "reason": "scripted"})
        facts = [
            {"fact": key, "verdict": "no", "reason": "scripted"}
            for key in re.findall(r"(?m)^- (f\d+):", prompt)
        ]
        body = {
            "claims": claims,
            "facts": facts,
            "contradiction": "no",
            "contradiction_reason": "",
        }
        return Reply(content=json.dumps(body), prompt_tokens=100, output_tokens=40)
