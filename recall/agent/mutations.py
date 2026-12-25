"""Deliberate damage to a finished answer, for mutants M06 and M10 only."""

import re
from typing import Any

from recall.agent.tools import Shown

Claims = list[dict[str, Any]]


def move_citations(claims: Claims, shown: dict[str, Shown]) -> Claims:
    """Point every citation at the next section that was shown, keeping the numbers valid."""
    order = list(shown)
    if len(order) < 2:
        return claims
    for claim in claims:
        for citation in claim["citations"]:
            key = order[(order.index(citation["section_id"]) + 1) % len(order)]
            item = shown[key]
            numbers = [min(n, len(item.sentences)) for n in citation["sentences"]]
            numbers = sorted(set(numbers))
            citation.update(
                section_id=key,
                sentences=numbers,
                quotes=[item.sentences[n - 1] for n in numbers],
                path=item.section.path,
                anchor=item.section.anchor,
                title=item.section.title,
                url=item.section.url,
                chunk_hash=item.section.chunk_hash,
            )
    return claims


def alter_numbers(claims: Claims) -> Claims:
    """Change every number in the answer, but not in the quotes."""

    def bump(found: re.Match[str]) -> str:
        return str(int(found[0]) * 2 + 1)

    for claim in claims:
        claim["text"] = re.sub(r"\d+", bump, claim["text"])
    return claims
