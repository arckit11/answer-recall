"""The simple methods ours has to beat (plan 8.2). B3, asking again, needs the agent."""

from recall.stale.candidates import Changes, StoredAnswer


def b1_page_changed(answer: StoredAnswer, changes: Changes) -> bool:
    return any(q.path in changes.pages for q in answer.quotes)


def b2_section_changed(answer: StoredAnswer, changes: Changes) -> bool:
    for quote in answer.quotes:
        change = changes.by_old.get((quote.path, quote.anchor))
        if change is None or change.kind in ("edited", "removed"):
            return True
    return False
