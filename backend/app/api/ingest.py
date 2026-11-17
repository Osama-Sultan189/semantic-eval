from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.common import JobAccepted, submit_job
from app.db.session import get_connection
from app.orchestration import CHAOS_TYPES, ingest_baseline, ingest_chaos

router = APIRouter(prefix="/ingest", tags=["ingest"])


class ChaosRequest(BaseModel):
    type: str
    size: int | None = None
    seed: int | None = None


@router.post("/baseline", status_code=202, response_model=JobAccepted)
def start_baseline_ingest() -> JobAccepted:
    def run() -> dict:
        with get_connection() as conn:
            return ingest_baseline(conn)

    return submit_job("ingest_baseline", {}, run)


@router.post("/chaos", status_code=202, response_model=JobAccepted)
def start_chaos_ingest(payload: ChaosRequest) -> JobAccepted:
    if payload.type not in CHAOS_TYPES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"unsupported chaos type: {payload.type!r}; expected one of {sorted(CHAOS_TYPES)}. "
                "'clean' is not implemented - see README Design decisions."
            ),
        )

    def run() -> dict:
        with get_connection() as conn:
            return ingest_chaos(conn, chaos_type=payload.type, size=payload.size, seed=payload.seed)

    return submit_job("ingest_chaos", payload.model_dump(), run)
