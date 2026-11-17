from fastapi import APIRouter
from sqlalchemy import text

from app.config import settings
from app.db.session import get_connection
from app.diagnostics.alerts import open_alerts

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/state")
def dashboard_state() -> dict:
    with get_connection() as conn:
        snapshots = conn.execute(
            text(
                "SELECT s.*, b.name AS batch_name, b.kind AS batch_kind "
                "FROM eval_snapshots s LEFT JOIN batches b ON b.id = s.batch_id "
                "ORDER BY s.id"
            )
        ).all()
        latest = snapshots[-1] if snapshots else None

        index_state = conn.execute(
            text("SELECT * FROM index_state ORDER BY built_at DESC LIMIT 1")
        ).first()

        alerts_rows = open_alerts(conn)

        displacements = conn.execute(
            text(
                "SELECT d.*, gq.text AS query_text, "
                "gold_chunk.content AS gold_chunk_content, "
                "culprit_chunk.content AS top_culprit_content "
                "FROM displacement_logs d "
                "LEFT JOIN gold_queries gq ON gq.id = d.query_id "
                "LEFT JOIN document_chunks gold_chunk ON gold_chunk.id = d.gold_chunk_id "
                "LEFT JOIN document_chunks culprit_chunk ON culprit_chunk.id = ("
                "  CASE WHEN array_length(d.culprit_chunk_ids, 1) > 0 "
                "       THEN d.culprit_chunk_ids[1] END"
                ") "
                "ORDER BY d.id DESC LIMIT 100"
            )
        ).all()

        batches = conn.execute(text("SELECT * FROM batches ORDER BY id")).all()
        calibration_rows = conn.execute(text("SELECT * FROM calibration")).all()
        current_job = conn.execute(
            text("SELECT * FROM jobs ORDER BY created_at DESC LIMIT 1")
        ).first()

    index_status = "healthy"
    if latest is not None and latest.ann_recall_at_10 < settings.recall_alert_threshold:
        index_status = "degraded"

    return {
        "latest_snapshot": dict(latest._mapping) if latest else None,
        "snapshots": [dict(r._mapping) for r in snapshots],
        "index_state": dict(index_state._mapping) if index_state else None,
        "index_status": index_status,
        "alerts": alerts_rows,
        "displacements": [dict(r._mapping) for r in displacements],
        "batches": [dict(r._mapping) for r in batches],
        "calibration": {r.key: dict(r._mapping) for r in calibration_rows},
        "current_job": dict(current_job._mapping) if current_job else None,
    }


@router.get("/umap")
def umap_points(sample: int = 5000) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            text(
                "SELECT up.chunk_id, up.x, up.y, up.batch_id, b.kind AS batch_kind "
                "FROM umap_points up JOIN batches b ON b.id = up.batch_id "
                "ORDER BY up.chunk_id LIMIT :sample"
            ),
            {"sample": sample},
        ).all()
    return [dict(r._mapping) for r in rows]
