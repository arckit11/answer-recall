from fastapi import APIRouter

from recall.api import schemas as S
from recall.api import views

router = APIRouter(prefix="/api")


@router.get("/results", response_model=S.Results)
def results() -> S.Results:
    return views.results()


@router.get("/runs", response_model=S.Runs)
def runs(include_fake: bool = False) -> S.Runs:
    return views.runs(include_fake)


@router.get("/runs/{run_id}", response_model=S.RunDetail)
def run(run_id: str) -> S.RunDetail:
    return views.run_detail(run_id)


@router.get("/runs/{run_id}/cases/{case_id}", response_model=S.CaseDetail)
def case(run_id: str, case_id: str) -> S.CaseDetail:
    return views.case_detail(run_id, case_id)


@router.get("/compare", response_model=S.Comparison)
def compare(a: str, b: str) -> S.Comparison:
    return views.compare(a, b)
