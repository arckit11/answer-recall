"""Local only. A demo build has no review routes at all."""

from fastapi import APIRouter, Depends, HTTPException

from recall.api import deps, views
from recall.api import schemas as S
from recall.evals import review

router = APIRouter(prefix="/api/review", dependencies=[Depends(deps.local_reviewer)])


@router.get("/cases", response_model=S.ReviewQueue)
def cases(state: deps.Shared, split: str = "heldout") -> S.ReviewQueue:
    return views.review_queue(state.db(), split)


@router.post("/cases/{item_id}")
def decide(item_id: str, body: S.ReviewAction) -> dict[str, str | None]:
    try:
        saved = review.apply(item_id, body.action, body.by, body.question, body.facts)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return saved.model_dump()


@router.get("/judge", response_model=S.JudgeQueue)
def judge() -> S.JudgeQueue:
    return views.judge_queue()


@router.post("/judge")
def label(body: S.JudgeLabel) -> dict[str, str]:
    try:
        return {"judge": review.label_claim(body.id, body.label, body.by)}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
