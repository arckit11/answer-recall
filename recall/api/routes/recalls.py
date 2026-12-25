from fastapi import APIRouter, HTTPException

from recall.api import deps, views
from recall.api import schemas as S
from recall.stale import correct

router = APIRouter(prefix="/api/recalls")


@router.get("", response_model=S.Recalls)
def recalls(state: deps.Shared) -> S.Recalls:
    return views.recalls(state.db())


@router.get("/{item_id}", response_model=S.RecallDetail)
def recall(item_id: int, state: deps.Shared) -> S.RecallDetail:
    return views.recall_detail(state.db(), item_id)


@router.post("/{item_id}/decision", response_model=S.RecallDetail)
def decide(item_id: int, body: S.Decision, state: deps.Shared) -> S.RecallDetail:
    """The only way a correction is ever published: a person pressing the button."""
    db = state.db()
    try:
        correct.decide(db, item_id, body.decision, state.embedder())
    except correct.AlreadyDecided as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return views.recall_detail(db, item_id)
