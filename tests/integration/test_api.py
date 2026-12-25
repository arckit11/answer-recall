import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from recall import paths
from tests import app_fixture

WRITE = {"x-recall": "1"}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # The fixture repoints these; monkeypatch puts them back afterwards.
    monkeypatch.setattr(paths, "REPORTS", paths.REPORTS)
    monkeypatch.setattr(paths, "DATASETS", paths.DATASETS)
    monkeypatch.delenv("RECALL_DEMO", raising=False)
    yield TestClient(app_fixture.build(tmp_path, web=tmp_path / "no-web"))


def test_unmeasured_results_say_why(client: TestClient) -> None:
    results = client.get("/api/results").json()
    assert results["harness"]["reason"]
    assert results["heldout"]["agent"] is None and results["heldout"]["reason"]
    assert results["method"]["reviewed"] == 0


def test_runs_leave_out_scripted_ones_unless_asked(client: TestClient) -> None:
    assert client.get("/api/runs").json()["runs"] == []
    rows = client.get("/api/runs?include_fake=true").json()["runs"]
    assert [(r["id"], r["is_baseline"], r["fake"]) for r in rows] == [
        ("fixture-baseline", True, True),
        ("fixture-broken", False, True),
    ]
    assert rows[1]["verdict"] == "block"


def test_comparison_and_case_show_the_failure(client: TestClient) -> None:
    compared = client.get("/api/compare?a=fixture-baseline&b=fixture-broken").json()
    assert compared["verdict"] == "block" and compared["now_failing"]
    case_id = compared["now_failing"][0]["case_id"]
    case = client.get(f"/api/runs/fixture-broken/cases/{case_id}").json()
    assert not case["attempts"][0]["passed"]
    assert case["baseline"][0]["passed"]


def test_unknown_things_are_404(client: TestClient) -> None:
    for url in ("/api/runs/nope", "/api/runs/fixture-baseline/cases/nope", "/api/recalls/99"):
        assert client.get(url).status_code == 404, url
    assert client.get("/api/no-such").status_code == 404


def test_writes_need_the_header(client: TestClient) -> None:
    response = client.post("/api/recalls/1/decision", json={"decision": "approved"})
    assert response.status_code == 403


def test_other_hosts_are_refused(client: TestClient) -> None:
    assert client.get("/api/runs", headers={"host": "attacker.example"}).status_code == 400


def test_approving_keeps_the_old_answer_and_happens_once(client: TestClient) -> None:
    url = "/api/recalls/1/decision"
    before = client.get("/api/recalls/1").json()
    after = client.post(url, json={"decision": "approved"}, headers=WRITE).json()
    assert after["row"]["decision"] == "approved"
    assert after["old_claims"] == before["old_claims"]
    assert client.post(url, json={"decision": "dismissed"}, headers=WRITE).status_code == 409


def test_review_writes_only_after_an_action_and_signs_it(client: TestClient) -> None:
    queue = client.get("/api/review/cases?split=heldout").json()
    assert queue["done"] == 0 and {i["status"] for i in queue["items"]} == {"unreviewed"}
    item = queue["items"][0]["id"]
    nameless = client.post(
        f"/api/review/cases/{item}", json={"action": "accept", "by": " "}, headers=WRITE
    )
    assert nameless.status_code == 422
    client.post(f"/api/review/cases/{item}", json={"action": "accept", "by": "Test"}, headers=WRITE)
    queue = client.get("/api/review/cases?split=heldout").json()
    assert queue["done"] == 1
    assert (queue["items"][0]["status"], queue["items"][0]["by"]) == ("reviewed", "Test")


def test_judge_verdict_is_hidden_until_labelled(client: TestClient) -> None:
    assert client.get("/api/review/judge").json()["items"][0]["judge"] is None
    revealed = client.post(
        "/api/review/judge", json={"id": "judge-1", "label": "no", "by": "Test"}, headers=WRITE
    )
    assert revealed.json() == {"judge": "yes"}


def test_the_demo_has_no_review_or_asking(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RECALL_DEMO", "1")
    assert client.get("/api/review/cases").status_code == 403
    body = {"question": "How much can a ConfigMap store?", "snapshot": "S3"}
    assert client.post("/api/ask", json=body, headers=WRITE).status_code == 503


def test_review_is_refused_from_another_machine(client: TestClient) -> None:
    remote = TestClient(client.app, base_url="http://localhost", client=("192.0.2.7", 5000))
    assert remote.get("/api/review/cases").status_code == 403


def test_asking_streams_steps_then_an_answer(client: TestClient) -> None:
    body = {"question": "How much data can a ConfigMap store?", "snapshot": "S3"}
    text = client.post("/api/ask", json=body, headers=WRITE).text
    events = [block.split("\n") for block in text.strip().split("\n\n")]
    kinds = [lines[0].removeprefix("event: ") for lines in events]
    assert kinds[0] == "step" and kinds[-1] == "answer"
    answer = json.loads(events[-1][1].removeprefix("data: "))
    assert answer["claims"][0]["citations"][0]["quotes"]


def test_asking_checks_its_input(client: TestClient) -> None:
    for body in ({"question": "?", "snapshot": "S3"}, {"question": "Pods?", "snapshot": "S9"}):
        assert client.post("/api/ask", json=body, headers=WRITE).status_code == 422
