import json
from pathlib import Path

import pytest

from recall import paths
from recall.evals import selftest_fake
from recall.llm.scripted import ScriptedAgent
from scripts import check_claims, check_evidence


@pytest.fixture(scope="module")
def evidence(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A baseline, then a good and a broken run of 'changed code', on the mini cases."""
    folder = tmp_path_factory.mktemp("evidence")
    datasets = folder / "datasets"
    datasets.mkdir()
    cases = selftest_fake.mini_cases()
    (datasets / "qa.dev.jsonl").write_text("".join(c.model_dump_json() + "\n" for c in cases))
    (datasets / "smoke.txt").write_text("".join(f"{c.id}\n" for c in cases))
    searcher = selftest_fake.mini_searcher(folder)
    reports = folder / "reports"
    runs = {
        "baseline": (ScriptedAgent(), "old"),
        "good": (ScriptedAgent(), "new"),
        "broken": (ScriptedAgent("wrong_answer"), "worse"),
    }
    for run_id, (agent, code) in runs.items():
        selftest_fake.run(run_id, searcher, agent, reports)
        path = reports / run_id / "manifest.json"
        manifest = json.loads(path.read_text())
        path.write_text(json.dumps({**manifest, "evidence_hash": code}))
    (reports / "baseline.json").write_text(json.dumps({"run_id": "baseline"}))
    return folder


@pytest.mark.parametrize(
    ("code", "passes", "says"),
    [
        ("old", True, "what the baseline measured"),
        ("new", True, "Passed"),
        ("worse", False, "Blocked"),
        ("never-run", False, "lacks a run of it"),
    ],
)
def test_evidence_check(evidence: Path, code: str, passes: bool, says: str) -> None:
    ok, message = check_evidence.check(evidence / "reports", evidence / "datasets", code)
    assert ok is passes and says in message


def test_claims_must_match_the_reports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "REPORTS", tmp_path / "reports")
    (tmp_path / "reports").mkdir()
    jobs = {"jobs": [{"gpu_hours": 1.25}, {"gpu_hours": None}]}
    (tmp_path / "reports" / "quota.json").write_text(json.dumps(jobs))
    text = (
        "# T\n\n## Results\n\nUsed <!-- claim:gpu.hours -->9.9<!-- /claim --> hours and caught "
        "<!-- claim:selftest.caught -->12<!-- /claim -->, which is 100% of them.\n\n## Next\n"
    )
    filled, problems = check_claims.fill(text)
    assert "-->1.2<!--" in filled and "-->not measured<!--" in filled
    assert len(problems) == 2
    assert check_claims.unmarked(filled) == ["'100%' in the results is not a claim"]
    assert check_claims.fill(filled)[1] == []
