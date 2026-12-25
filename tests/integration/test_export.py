import json
from pathlib import Path

import pytest

from recall import paths
from scripts import export_demo
from tests import app_fixture


def test_demo_export_keeps_links_honest_and_stops_on_a_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paths, "REPORTS", paths.REPORTS)
    monkeypatch.setattr(paths, "DATASETS", paths.DATASETS)
    monkeypatch.setenv("RECALL_DEMO", "1")
    app = app_fixture.build(tmp_path, web=tmp_path / "no-web")
    out = tmp_path / "demo"
    # The fixture's runs are scripted, which the public list leaves out, so export them directly.
    exporter = export_demo.Exporter(app, out)
    exporter.run()
    exporter.one_run("fixture-broken", "fixture-baseline")

    detail = json.loads((out / "runs" / "fixture-broken.json").read_text())
    for row in detail["cases"]:
        saved = out / "runs" / "fixture-broken" / "cases" / f"{row['case_id']}.json"
        assert saved.exists() == row["has_detail"]
    meta = json.loads((out / "meta.json").read_text())
    assert meta["demo"] and not meta["live"]["available"]

    export_demo.scan(out, export_demo.forbidden())
    (out / "leak.json").write_text(json.dumps({"x": "KGAT_" + "0" * 32}))
    with pytest.raises(export_demo.Unsafe):
        export_demo.scan(out, export_demo.forbidden())
