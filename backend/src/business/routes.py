from fastapi import APIRouter, HTTPException

from src.config.settings import Session
from src.constants.workflow import Decision, Stage
from src.services import reviews, runs

from .work_orders import work_orders

router = APIRouter()


@router.get("/domain/tone-hole-bench/{run_id}", summary="读取各维修检查台的分流单与签发用时")
def read_tone_hole_bench(run_id: str):
    with Session() as db:
        run = runs.require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "计算完成后才能读取维修分流单。")
        review = reviews.lookup(db, run_id)
        approved = review.samples if review and review.decision == Decision.APPROVE.value else []
        return {"run_id": run.id, **work_orders(run.result["rows"], approved)}
