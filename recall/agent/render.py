"""How a section is shown to a model: numbered sentences, so they can be cited by number."""

from collections.abc import Sequence


def numbered(label: str, title: str, sentences: Sequence[str]) -> str:
    lines = [f"Section {label}: {title}"]
    lines += [f"[{i}] {sentence}" for i, sentence in enumerate(sentences, start=1)]
    return "\n".join(lines)
