"""Check what the agent cites, and fill in the quotes from the sentence numbers."""

from typing import Any

from pydantic import BaseModel, Field, field_validator

from recall.agent.tools import Shown


class Citation(BaseModel):
    section_id: str
    sentences: list[int]

    @field_validator("section_id", mode="before")
    @classmethod
    def as_text(cls, value: Any) -> str:
        return str(value).strip().removeprefix("Section").strip()


class Claim(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)


class Submission(BaseModel):
    status: str
    claims: list[Claim] = Field(default_factory=list)
    missing: str = ""


def claim_errors(claim: Claim, shown: dict[str, Shown], max_sentences: int) -> list[str]:
    if not claim.citations:
        return ["has no citation"]
    errors = []
    total = 0
    for citation in claim.citations:
        section = shown.get(citation.section_id)
        if section is None:
            errors.append(f"cites section {citation.section_id}, which you were not shown")
            continue
        numbers = set(citation.sentences)
        total += len(numbers)
        if not numbers:
            errors.append(f"cites no sentence of section {citation.section_id}")
        bad = sorted(n for n in numbers if not 1 <= n <= len(section.sentences))
        if bad:
            errors.append(
                f"cites sentences {bad} of section {citation.section_id}, which has "
                f"{len(section.sentences)}"
            )
    if total > max_sentences:
        errors.append(f"cites {total} sentences, more than {max_sentences}")
    return errors


def check(claims: list[Claim], shown: dict[str, Shown], max_sentences: int) -> dict[int, list[str]]:
    """Errors by claim number, starting at 1."""
    found = {i: claim_errors(c, shown, max_sentences) for i, c in enumerate(claims, start=1)}
    return {i: errors for i, errors in found.items() if errors}


def quoted(claim: Claim, shown: dict[str, Shown]) -> dict[str, Any]:
    citations = []
    for citation in claim.citations:
        item = shown[citation.section_id]
        numbers = sorted(set(citation.sentences))
        citations.append(
            {
                "section_id": citation.section_id,
                "sentences": numbers,
                "quotes": [item.sentences[n - 1] for n in numbers],
                "path": item.section.path,
                "anchor": item.section.anchor,
                "title": item.section.title,
                "url": item.section.url,
                "chunk_hash": item.section.chunk_hash,
                "snapshot": item.section.snapshot_id,
            }
        )
    return {"text": claim.text, "citations": citations}
