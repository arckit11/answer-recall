"""Turn Hugo Markdown into plain text without losing facts held in shortcodes (plan 4.2)."""

import re
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

FEATURE_GATES = "content/en/docs/reference/command-line-tools-reference/feature-gates"
GLOSSARY = "content/en/docs/reference/glossary"
HEADINGS = {
    "whatsnext": "What's next",
    "prerequisites": "Before you begin",
    "cleanup": "Cleaning up",
    "objectives": "Objectives",
    "seealso": "See Also",
    "synopsis": "Synopsis",
    "options": "Options",
}
LABELS = {"note": "Note: ", "caution": "Caution: ", "warning": "Warning: "}
# Shortcodes whose tags disappear and whose inner text stays as it is.
TRANSPARENT = {"tabs", "table", "example", "pageinfo"}
# Layout or boilerplate that carries no fact.
DROPPED = {"thirdparty-content", "page-api-reference"}

SHORTCODE = re.compile(r"\{\{[<%]\s*(.*?)\s*/?\s*[%>]\}\}", re.DOTALL)
ESCAPED = re.compile(r"\{\{([<%])/\*(.*?)\*/([%>])\}\}", re.DOTALL)
ARGUMENT = re.compile(r'(?:([\w-]+)\s*=\s*)?("(?:[^"\\]|\\.)*"|`[^`]*`|[^\s"`]+)')
FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)


@dataclass
class Site:
    """Everything a shortcode may need from the same commit as the page."""

    root: Path
    version: str
    latest: str
    patch_version: str
    gates: dict[str, dict[str, Any]]
    glossary: dict[str, dict[str, str]]
    unknown: Counter[str] = field(default_factory=Counter)
    seen: int = 0


def front_matter(text: str) -> tuple[dict[str, Any], str]:
    found = FRONT_MATTER.match(text)
    if not found:
        return {}, text
    try:
        meta = yaml.safe_load(found.group(1))
    except yaml.YAMLError:
        meta = None
    return (meta if isinstance(meta, dict) else {}), text[found.end() :]


def load_site(root: Path) -> Site:
    hugo = tomllib.loads((root / "hugo.toml").read_text())
    params = hugo["params"]
    version = str(params["version"]).lstrip("v")
    patch = f"{version}.0"
    schedule = root / "data" / "releases" / "schedule.yaml"
    if schedule.exists():
        for release in yaml.safe_load(schedule.read_text())["schedules"]:
            if str(release.get("release")) == version and release.get("previousPatches"):
                patch = str(release["previousPatches"][0]["release"])
    gates = {}
    for path in sorted((root / FEATURE_GATES).glob("*.md")):
        meta, body = front_matter(path.read_text())
        if meta.get("stages"):
            gates[str(meta.get("title"))] = {**meta, "body": body}
    glossary = {}
    for path in sorted((root / GLOSSARY).glob("*.md")):
        meta, body = front_matter(path.read_text())
        if meta.get("id"):
            glossary[str(meta["id"])] = {"title": str(meta.get("title", "")), "body": body}
    return Site(root, version, str(params["latest"]).lstrip("v"), patch, gates, glossary)


def parse_shortcode(inner: str) -> tuple[str, list[str], dict[str, str]]:
    parts = inner.split(None, 1)
    name = parts[0] if parts else ""
    if name == "/" and len(parts) > 1:  # `{{< /note >}}` written with a space
        name, parts = "/" + parts[1].split()[0], [""]
    positional: list[str] = []
    named: dict[str, str] = {}
    for key, raw in ARGUMENT.findall(parts[1] if len(parts) > 1 else ""):
        value = raw[1:-1] if raw[:1] in ('"', "`") else raw
        value = value.replace('\\"', '"')
        if key:
            named[key] = value
        else:
            positional.append(value)
    return name, positional, named


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def gate_state(name: str, site: Site) -> str:
    gate = site.gates.get(name)
    if gate is None:
        return f"Feature state: not recorded (feature gate {name})."
    stage = gate["stages"][-1]
    kind, since = str(stage["stage"]), str(stage.get("fromVersion", ""))
    default = "enabled" if stage.get("defaultValue") is True else "disabled"
    locked = " and locked" if stage.get("locked") else ""
    text = (
        f"Feature state: Kubernetes v{since}, {kind}, {default} by default{locked} "
        f"(feature gate {name})."
    )
    # The website shows only the last stage. That the gate is gone is also true, so it follows.
    if gate.get("removed"):
        until = stage.get("toVersion")
        after = f" after Kubernetes v{until}" if until else ""
        text += f" The feature gate has since been removed{after}."
    return text


def feature_state(args: list[str], named: dict[str, str], meta: dict[str, Any], site: Site) -> str:
    if gate := named.get("feature_gate_name"):
        return f"\n{gate_state(gate, site)}\n"
    state = named.get("state") or (args[0] if args else "")
    version = str(named.get("for_k8s_version") or meta.get("version") or site.version).lstrip("v")
    return f"\nFeature state: Kubernetes v{version}, {state}.\n"


def skew(args: list[str], site: Site) -> str | None:
    if not args:
        return None
    major, minor = site.version.split(".")[:2]
    latest_major, latest_minor = site.latest.split(".")[:2]
    what = args[0]
    offset = int(args[1]) if len(args) > 1 else 0
    separator = args[2] if len(args) > 2 and args[2] else "."
    table = {
        "currentVersion": site.version,
        "currentPatchVersion": site.patch_version,
        "latestVersion": site.latest,
        "nextMinorVersion": f"{latest_major}.{int(latest_minor) + 1}",
        "prevMinorVersion": f"{latest_major}.{int(latest_minor) - 1}",
        "oldestMinorVersion": f"{latest_major}.{int(latest_minor) - 2}",
        "currentVersionAddMinor": f"{major}{separator}{int(minor) + offset}",
        "latestVersionAddMinor": f"{latest_major}{separator}{int(latest_minor) + offset}",
    }
    return table.get(what)


def fenced(path: Path, language: str) -> str:
    return f"\n```{language}\n{path.read_text().rstrip()}\n```\n"


def include_file(site: Site, folder: str, name: str) -> Path | None:
    """The named file inside the folder, never outside the snapshot."""
    base = (site.root / folder).resolve()
    target = (base / name.lstrip("/")).resolve()
    return target if target.is_relative_to(base) and target.is_file() else None


def replace_shortcode(inner: str, meta: dict[str, Any], site: Site, depth: int) -> str:
    name, args, named = parse_shortcode(inner)
    if name.startswith("/"):
        return "\n```\n" if name == "/highlight" else ""
    site.seen += 1
    first = args[0] if args else ""
    if name == "feature-state":
        return feature_state(args, named, meta, site)
    if name == "glossary_tooltip":
        term = site.glossary.get(named.get("term_id", ""), {}).get("title")
        return named.get("text") or term or named.get("term_id", "").replace("-", " ")
    if name == "glossary_definition":
        entry = site.glossary.get(named.get("term_id", ""))
        if entry is None:
            return ""
        body = entry["body"]
        if named.get("length") != "all":
            body = body.split("<!--more-->")[0]
        body = body.replace("<!--more-->", "").strip()
        if prefix := named.get("prepend"):
            body = f"{prefix} {body[:1].lower()}{body[1:]}"
        return f"\n{expand(body, meta, site, depth + 1)}\n"
    if name in LABELS:
        return f"\n{LABELS[name]}"
    if name == "alert":
        return f"\n{named.get('title', 'Note')}: "
    if name in ("code_sample", "code", "codenew"):
        file = named.get("file") or first
        path = include_file(site, "content/en/examples", file)
        if path:
            return fenced(path, path.suffix.lstrip(".").replace("yml", "yaml"))
    if name == "include":
        # Hugo looks in the page's own bundle first, then in the shared includes folder.
        folders = [f for f in (str(meta.get("_dir", "")), "content/en/includes") if f]
        path = next((p for f in folders if (p := include_file(site, f, first))), None)
        if path and depth < 3:
            _, body = front_matter(path.read_text())
            return f"\n{expand(body, meta, site, depth + 1)}\n"
    if name == "skew" and (value := skew(args, site)) is not None:
        return value
    if name == "param" and first in ("version", "latest"):
        return f"v{site.version if first == 'version' else site.latest}"
    if name == "version-check":
        minimum = str(meta.get("min-kubernetes-server-version", "")).strip()
        need = f"Your Kubernetes server must be at or later than version {minimum}. "
        return f"\n{need if minimum else ''}To check the version, enter kubectl version.\n"
    if name == "heading":
        return HEADINGS.get(first, first)
    if name == "tab":
        return f"\n{named.get('name', first)}:\n\n"
    if name == "highlight":
        return f"\n```{first}\n"
    if name == "details":
        return f"\n{named.get('summary', '')}\n"
    if name == "figure":
        words = [named.get("title", ""), named.get("caption", "")]
        text = " ".join(w for w in words if w) or named.get("alt", "")
        return f"\nFigure: {text}\n" if text else ""
    if name == "mermaid":
        return "\nDiagram source:\n"
    if name == "api-reference":
        page = first or named.get("page", "")
        return named.get("text") or f"API reference for {page.split('/')[-1]}"
    if name == "legacy-repos-deprecation":
        return (
            "\nThe legacy package repositories (apt.kubernetes.io and yum.kubernetes.io) have been "
            "deprecated and frozen starting from September 13, 2023.\n"
        )
    if name in ("link", "relref"):
        return named.get("text") or first
    if name in TRANSPARENT or name in DROPPED:
        return ""
    site.unknown[name] += 1
    return ""


def expand(text: str, meta: dict[str, Any], site: Site, depth: int = 0) -> str:
    """Replace every shortcode. Shortcodes shown literally in the docs are kept as written."""
    literal: list[str] = []

    def keep(found: re.Match[str]) -> str:
        literal.append(f"{{{{{found[1]}{found[2]}{found[3]}}}}}")
        return f"\x00{len(literal) - 1}\x00"

    text = ESCAPED.sub(keep, text)
    text = re.sub(
        r"\{\{[<%]\s*comment\s*[%>]\}\}.*?\{\{[<%]\s*/\s*comment\s*[%>]\}\}",
        "",
        text,
        flags=re.DOTALL,
    )
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    # A label such as "Note: " should start the body's first line, not sit alone above it.
    text = re.sub(r"(\{\{[<%]\s*(?:note|caution|warning|alert)\b[^}]*[%>]\}\})\s*", r"\1", text)
    text = SHORTCODE.sub(lambda m: replace_shortcode(m[1], meta, site, depth), text)
    return re.sub(r"\x00(\d+)\x00", lambda m: literal[int(m[1])], text)
