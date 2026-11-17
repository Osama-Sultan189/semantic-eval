from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.common import JobAccepted, submit_job
from app.db.session import get_connection
from app.orchestration import reindex as reindex_orchestration

router = APIRouter(prefix="/index", tags=["index"])


class ReindexRequest(BaseModel):
    mode: str = "reindex"


@router.post("/reindex", status_code=202, response_model=JobAccepted)
def start_reindex(payload: ReindexRequest) -> JobAccepted:
    if payload.mode not in {"reindex", "rebuild"}:
        raise HTTPException(status_code=400, detail=f"unknown mode: {payload.mode!r}")

    def run() -> dict:
        with get_connection() as conn:
            return reindex_orchestration(conn, mode=payload.mode)

    return submit_job("reindex", payload.model_dump(), run)
