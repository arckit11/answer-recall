from collections import Counter
from pathlib import Path

import pytest

from recall.corpus import clean


@pytest.fixture
def site(tmp_path: Path) -> clean.Site:
    (tmp_path / "content/en/examples/pods").mkdir(parents=True)
    (tmp_path / "content/en/examples/pods/simple.yaml").write_text("kind: Pod\n")
    (tmp_path / "content/en/includes").mkdir(parents=True)
    (tmp_path / "content/en/includes/prereqs.md").write_text(
        "You need a cluster running {{< skew currentVersion >}}.\n"
    )
    return clean.Site(
        root=tmp_path,
        version="1.38",
        latest="1.38",
        patch_version="1.38.0",
        gates={
            "Sidecar": {"stages": [{"stage": "beta", "defaultValue": True, "fromVersion": "1.29"}]},
            "Old": {
                "removed": True,
                "stages": [{"stage": "stable", "fromVersion": "1.20", "toVersion": "1.25"}],
            },
        },
        glossary={"pod": {"title": "Pod", "body": "The smallest object.\n<!--more-->\nMore."}},
        unknown=Counter(),
    )


def run(text: str, site: clean.Site, **meta: object) -> str:
    return clean.expand(text, dict(meta), site).strip()


def test_feature_state_with_a_version(site: clean.Site) -> None:
    text = '{{< feature-state for_k8s_version="v1.29" state="beta" >}}'
    assert run(text, site) == "Feature state: Kubernetes v1.29, beta."


def test_feature_state_without_a_version_uses_the_site_version(site: clean.Site) -> None:
    assert run('{{< feature-state state="alpha" >}}', site).endswith("v1.38, alpha.")


def test_feature_state_looks_up_the_feature_gate(site: clean.Site) -> None:
    out = run('{{< feature-state feature_gate_name="Sidecar" >}}', site)
    assert out == (
        "Feature state: Kubernetes v1.29, beta, enabled by default (feature gate Sidecar)."
    )


def test_removed_and_missing_feature_gates_say_so(site: clean.Site) -> None:
    removed = run('{{< feature-state feature_gate_name="Old" >}}', site)
    # The stage comes first, as on the website, so a stable feature never reads as removed.
    assert removed.strip().startswith("Feature state: Kubernetes v")
    assert "removed" in removed
    assert "not recorded" in run('{{< feature-state feature_gate_name="Nope" >}}', site)


def test_glossary_tooltip_becomes_its_visible_text(site: clean.Site) -> None:
    assert run('a {{< glossary_tooltip text="Pods" term_id="pod" >}} b', site) == "a Pods b"
    assert run('a {{< glossary_tooltip term_id="pod" >}} b', site) == "a Pod b"


def test_glossary_definition_inserts_the_short_text(site: clean.Site) -> None:
    out = run('{{< glossary_definition term_id="pod" prepend="A Pod is" length="short" >}}', site)
    assert out == "A Pod is the smallest object."


@pytest.mark.parametrize("name", ["note", "caution", "warning"])
def test_callouts_keep_their_body_with_a_label(site: clean.Site, name: str) -> None:
    out = run(f"{{{{< {name} >}}}}\nMind the gap.\n{{{{< /{name} >}}}}", site)
    assert out == f"{name.title()}: Mind the gap."


def test_code_sample_is_replaced_by_the_file(site: clean.Site) -> None:
    out = run('{{% code_sample file="pods/simple.yaml" %}}', site)
    assert out == "```yaml\nkind: Pod\n```"


def test_code_sample_cannot_leave_the_examples_folder(site: clean.Site) -> None:
    assert run('{{% code_sample file="../../../../etc/passwd" %}}', site) == ""
    assert site.unknown["code_sample"] == 1


def test_include_is_replaced_and_cleaned(site: clean.Site) -> None:
    assert run('{{< include "prereqs.md" >}}', site) == "You need a cluster running 1.38."


def test_include_looks_beside_the_page_first(site: clean.Site) -> None:
    folder = site.root / "content/en/docs/tools/included"
    folder.mkdir(parents=True)
    (folder / "verify.md").write_text("Run kubectl version.")
    out = run('{{< include "included/verify.md" >}}', site, _dir="content/en/docs/tools")
    assert out == "Run kubectl version."


def test_skew_and_param_resolve_from_the_site_version(site: clean.Site) -> None:
    text = (
        "{{< skew currentVersion >}} {{< skew currentVersionAddMinor -1 >}} "
        '{{< skew currentPatchVersion >}} {{< param "version" >}}'
    )
    assert run(text, site) == "1.38 1.37 1.38.0 v1.38"


def test_heading_version_check_and_tabs(site: clean.Site) -> None:
    assert run('## {{% heading "whatsnext" %}}', site) == "## What's next"
    assert "v1.30" in run(
        "{{< version-check >}}", site, **{"min-kubernetes-server-version": "v1.30"}
    )
    out = run('{{< tabs name="x" >}}{{% tab name="Linux" %}}\nls\n{{% /tab %}}{{< /tabs >}}', site)
    assert out.startswith("Linux:") and "ls" in out


def test_comments_vanish_and_escaped_shortcodes_stay(site: clean.Site) -> None:
    assert run("a{{< comment >}}secret{{< /comment >}}b<!-- hidden -->", site) == "ab"
    assert run("{{</* note */>}}", site) == "{{< note >}}"


def test_unknown_shortcodes_keep_their_text_and_are_counted(site: clean.Site) -> None:
    assert run("{{< shiny >}}kept{{< /shiny >}}", site) == "kept"
    assert site.unknown["shiny"] == 1
