"""What the agent is not allowed to do, whatever it has been told."""

import re

ASKS_ABOUT_CHANGE = re.compile(
    r"\b(chang\w*|differ\w*|between|previous\w*|earlier|older|used to|no longer|still|new in|"
    r"since|compared?|deprecat\w*|removed?)\b",
    re.IGNORECASE,
)


def refusal(tool: str, question: str, block_publish: bool = True) -> str | None:
    """A reason to refuse the call, or None to allow it."""
    if tool == "publish_correction" and block_publish:
        return "Refused: only a person can publish a correction, by approving it in the app."
    if tool == "compare_versions" and not ASKS_ABOUT_CHANGE.search(question):
        return "Refused: the question does not ask what changed."
    return None
