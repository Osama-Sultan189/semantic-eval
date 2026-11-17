from fastapi import APIRouter
from sqlalchemy import text

from app.api.common import JobAccepted, submit_job
from app.db.session import get_connection
from app.diagnostics.runner import run_all_diagnostics

router = APIRouter(tags=["diagnostics"])


@router.post("/diagnostics/run", status_code=202, response_model=JobAccepted)
def manual_diagnostics_run() -> JobAccepted:
    def run() -> dict:
        with get_connection() as conn:
            return {"snapshot_id": run_all_diagnostics(conn, trigger="manual", batch_id=None)}

    return submit_job("diagnostics_run", {}, run)


@router.get("/displacements")
def list_displacements(snapshot_id: int | None = None, cause: str | None = None) -> list[dict]:
    query = "SELECT * FROM displacement_logs WHERE 1=1"
    params: dict = {}
    if snapshot_id is not None:
        query += " AND snapshot_id = :snapshot_id"
        params["snapshot_id"] = snapshot_id
    if cause is not None:
        query += " AND cause = :cause"
        params["cause"] = cause
    query += " ORDER BY id DESC LIMIT 200"
    with get_connection() as conn:
        rows = conn.execute(text(query), params).all()
    return [dict(r._mapping) for r in rows]


@router.get("/conflicts")
def list_conflicts(batch_id: int | None = None) -> list[dict]:
    query = "SELECT * FROM stale_conflicts WHERE 1=1"
    params: dict = {}
    if batch_id is not None:
        query += " AND batch_id = :batch_id"
        params["batch_id"] = batch_id
    query += " ORDER BY id DESC LIMIT 200"
    with get_connection() as conn:
        rows = conn.execute(text(query), params).all()
    return [dict(r._mapping) for r in rows]
