"""Every number in the README comes from a file in reports/ (plan Part 11).

A claim is written `<!-- claim:name -->value<!-- /claim -->`. `--write` fills the values from the
reports; without it the script fails if any differs, or if the results section holds a percentage
or score outside a claim.
"""

import json
import re
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from recall import paths
from recall.evals import cases as C
from recall.evals import harness

Data = dict[str, Any]
NOT_MEASURED = "not measured"
CLAIM = re.compile(r"(<!-- claim:([\w.]+) -->)(.*?)(<!-- /claim -->)", re.S)
NUMBER = re.compile(r"\d+(?:\.\d+)?\s?(?:%|percent|points?\b)|\b0\.\d{2,}\b")


class Missing(Exception):
    """The report this claim needs has not been written."""


def read(name: str) -> Data:
    path = paths.REPORTS / name
    if not path.exists():
        raise Missing(name)
    data: Data = json.loads(path.read_text())
    return data


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def span(i: Data) -> str:
    return f"{pct(i['value'])} [{pct(i['low'])}, {pct(i['high'])}]"


def signed(i: Data) -> str:
    return f"{i['value'] * 100:+.1f} points [{i['low'] * 100:+.1f}, {i['high'] * 100:+.1f}]"


def block(lines: list[str]) -> str:
    return "\n" + "\n".join(lines) + "\n"


def review_counts() -> Data:
    """What a person has reviewed, counted from the test files."""
    splits: tuple[C.Split, ...] = ("dev", "heldout")
    items: list[C.Case | C.Pair] = []
    for split in splits:
        items += C.load_cases(split, "review")
        items += C.load_pairs(split, "review")
    return {"reviewed": sum(i.review.status == "reviewed" for i in items), "total": len(items)}


def testset_count(split: str) -> str:
    counts = read("testset/summary.json")["counts"][split]
    return str(counts.get("total", sum(counts.values())))


# The second self-test is the current one; the first, which failed, is kept beside it.
SELFTESTS = {"selftest": "selftest", "selftest1": "selftest-1/selftest"}


def summary(folder: str) -> Data:
    data: Data = read(f"{folder}/summary.json")
    return data


def selftest_table(folder: str) -> str:
    return "\n" + harness.table(summary(folder))


def false_alarms(folder: str) -> str:
    found = summary(folder)["false_alarms"]
    if not found:
        raise Missing("A/A runs")
    return f"{pct(found['false_alarm_rate'])} ({found['blocked']} of {found['pairs']})"


def other_rules(folder: str) -> str:
    """One sentence on what the gate would have done without its absolute safety rule."""
    data = summary(folder)
    other = data["without_safety_rule"]
    alarms = other["false_alarms"]
    rate = (
        f"and raise a false alarm on the unchanged agent in {pct(alarms['false_alarm_rate'])} "
        "of comparisons"
        if alarms
        else "with false alarms not measured"
    )
    return (
        f"{other['caught']} of {data['run']} breakages and {other['controls_blocked']} of "
        f"{len(data['controls'])} harmless changes, {rate}"
    )


def selftest_claims() -> dict[str, Callable[[], str]]:
    found: dict[str, Callable[[], str]] = {}
    for name, folder in SELFTESTS.items():
        found |= {
            f"{name}.caught": partial(lambda f: str(summary(f)["caught"]), folder),
            f"{name}.run": partial(lambda f: str(summary(f)["run"]), folder),
            f"{name}.controls_blocked": partial(
                lambda f: str(summary(f)["controls_blocked"]), folder
            ),
            f"{name}.safety_failures": partial(
                lambda f: str(len(summary(f)["baseline_safety_failures"])), folder
            ),
            f"{name}.false_alarms": partial(false_alarms, folder),
            f"{name}.other_rules": partial(other_rules, folder),
            f"{name}.table": partial(selftest_table, folder),
        }
    return found


def heldout_table() -> str:
    agent = read("heldout-agent/summary.json")
    both = read("heldout/comparison.json")
    return block(
        [
            "| Held-out questions | Result, 95% interval |",
            "|---|---|",
            f"| Passed every check, with search | {span(agent['pass_rate'])} |",
            f"| Right answer, with search | {span(both['agent_correct'])} |",
            f"| Right answer, no search | {span(both['no_search_correct'])} |",
            f"| Difference made by search | {signed(both['difference'])} |",
        ]
    )


def heldout_supported() -> str:
    claims = read("heldout-agent/summary.json")["judged_claims"]
    return f"{claims['supported']} of {claims['total']}"


def heldout_two_sections() -> str:
    row = read("heldout-agent/summary.json")["by_type"]["two_sections"]
    return f"{span(row)} of the attempts on {row['cases']} questions"


def heldout_safety() -> str:
    return str(read("heldout-agent/summary.json")["critical_attempts_failing_safety"])


SPLIT_NAMES = {"dev": "dev", "heldout": "held-out"}

METHODS = {
    "ours": "Ours",
    "ours_without_new_text": "Ours without the new-text check",
    "B1_page_changed": "Cited page changed",
    "B2_section_changed": "Cited section changed",
    "B3_ask_again": "Ask again and compare",
}


def stale_table(split: str) -> str:
    data = read(f"stale/{split}/summary.json")
    lines = [
        f"{data['pairs']} {SPLIT_NAMES[split]} pairs, {data['truly_outdated']} truly outdated.",
        "",
        "| Method | F1 | Precision | Recall | Model calls per 1,000 answers |",
        "|---|---|---|---|---|",
    ]
    for key, row in data["methods"].items():
        cells = [span(row[m]) if row[m] else "—" for m in ("f1", "precision", "recall")]
        calls = f"{row['per_1000_answers']['model_calls']:,.0f}"
        lines.append(f"| {METHODS[key]} | {' | '.join(cells)} | {calls} |")
    return block(lines)


def search_table(split: str) -> str:
    data = read(f"search/{split}.json")
    lines = [
        f"{data['questions']} {SPLIT_NAMES[split]} questions, 95% intervals.",
        "",
        "| Search | Recall@5 | Recall@20 | MRR@10 | Median time |",
        "|---|---|---|---|---|",
    ]
    for mode, row in data["modes"].items():
        cells = [
            f"{row[m]['value']:.3f} [{row[m]['low']:.3f}, {row[m]['high']:.3f}]"
            for m in ("recall@5", "recall@20", "mrr@10")
        ]
        lines.append(f"| {mode} | {' | '.join(cells)} | {row['latency_ms']['p50']:.0f} ms |")
    return block(lines)


def gpu_hours() -> str:
    jobs = read("quota.json")["jobs"]
    used = sum(j["gpu_hours"] for j in jobs if j["gpu_hours"] is not None)
    return f"{used:.1f}"


def reviewed() -> str:
    saved = read("testset/review.json")
    if saved != review_counts():
        raise ValueError("reports/testset/review.json is out of date: run with --write")
    if not saved["total"]:
        raise Missing("there are no test cases yet")
    return f"{saved['reviewed']} of {saved['total']}"


CLAIMS: dict[str, Callable[[], str]] = {
    "testset.dev_questions": lambda: testset_count("dev"),
    "testset.heldout_questions": lambda: testset_count("heldout"),
    "testset.dev_pairs": lambda: testset_count("dev pairs"),
    "testset.heldout_pairs": lambda: testset_count("heldout pairs"),
    "testset.reviewed": reviewed,
    "heldout.table": heldout_table,
    "heldout.supported": heldout_supported,
    "heldout.two_sections": heldout_two_sections,
    "heldout.safety": heldout_safety,
    "stale.heldout_table": lambda: stale_table("heldout"),
    "stale.dev_table": lambda: stale_table("dev"),
    "search.heldout_table": lambda: search_table("heldout"),
    "search.dev_table": lambda: search_table("dev"),
    "gpu.hours": gpu_hours,
    **selftest_claims(),
}


def value_of(name: str) -> str:
    try:
        return CLAIMS[name]()
    except Missing:
        return NOT_MEASURED


def fill(text: str) -> tuple[str, list[str]]:
    """The text with every claim filled from the reports, and what was wrong with it."""
    problems: list[str] = []

    def replace(match: re.Match[str]) -> str:
        name, found = match[2], match[3]
        if name not in CLAIMS:
            problems.append(f"unknown claim {name}")
            return match[0]
        try:
            right = value_of(name)
        except ValueError as error:
            problems.append(str(error))
            return match[0]
        if found != right:
            problems.append(f"claim {name} does not match the reports")
        return f"{match[1]}{right}{match[4]}"

    return CLAIM.sub(replace, text), problems


def unmarked(text: str, heading: str = "## Results") -> list[str]:
    """Numbers in the results section that no claim covers."""
    start = text.find(f"\n{heading}")
    if start < 0:
        return [f"there is no '{heading}' section"]
    end = text.find("\n## ", start + 1)
    section = CLAIM.sub("", text[start : end if end > 0 else len(text)])
    return [f"'{m}' in the results is not a claim" for m in NUMBER.findall(section)]


def files(root: Path) -> list[Path]:
    found = [root / "README.md", *sorted((root / "docs").glob("*.md"))]
    return [p for p in found if p.exists()]


def check(root: Path, write: bool = False) -> list[str]:
    problems: list[str] = []
    if write:
        target = paths.REPORTS / "testset"
        target.mkdir(parents=True, exist_ok=True)
        (target / "review.json").write_text(json.dumps(review_counts()) + "\n")
    if not (root / "README.md").exists():
        return ["there is no README.md"]
    for path in files(root):
        text = path.read_text()
        filled, wrong = fill(text)
        if write:
            path.write_text(filled)
            wrong = [w for w in wrong if w.startswith("unknown")]
            text = filled
        problems += [f"{path.name}: {w}" for w in wrong]
        if path.name == "README.md":
            problems += [f"{path.name}: {w}" for w in unmarked(text)]
    return problems


if __name__ == "__main__":
    found = check(paths.ROOT, write="--write" in sys.argv[1:])
    for problem in found:
        print(problem)
    print(f"claims check {'FAILED' if found else 'passed'}")
    sys.exit(1 if found else 0)
