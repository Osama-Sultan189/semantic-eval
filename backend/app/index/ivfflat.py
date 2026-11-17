"""Create, reindex and rebuild the IVFFlat index, recording every action."""

import math

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import settings

INDEX_NAME = "document_chunks_embedding_ivfflat_idx"


def _row_count(conn: Connection) -> int:
    return conn.execute(text("SELECT count(*) FROM document_chunks")).scalar_one()


def _lists_for(rows: int) -> int:
    return settings.ivfflat_lists or max(1, round(math.sqrt(rows)))


def _record_index_state(
    conn: Connection, *, lists: int, rows: int, batch_id: int | None, action: str
) -> None:
    conn.execute(
        text(
            "INSERT INTO index_state (index_name, lists, built_on_rows, built_after_batch, action) "
            "VALUES (:name, :lists, :rows, :batch_id, :action)"
        ),
        {"name": INDEX_NAME, "lists": lists, "rows": rows, "batch_id": batch_id, "action": action},
    )


def _create_or_rebuild(conn: Connection, *, batch_id: int | None, action: str) -> int:
    rows = _row_count(conn)
    lists = _lists_for(rows)
    conn.execute(text("SET LOCAL maintenance_work_mem = '512MB'"))
    conn.execute(text(f"DROP INDEX IF EXISTS {INDEX_NAME}"))
    conn.execute(
        text(
            f"CREATE INDEX {INDEX_NAME} ON document_chunks "
            f"USING ivfflat (embedding vector_cosine_ops) WITH (lists = {lists})"
        )
    )
    _record_index_state(conn, lists=lists, rows=rows, batch_id=batch_id, action=action)
    conn.commit()
    return lists


def create_index(conn: Connection, *, batch_id: int | None = None) -> int:
    """Create the index fresh. Call this after the baseline is loaded, so its
    centroids reflect batch 1 only - later batches will drift away from them."""
    return _create_or_rebuild(conn, batch_id=batch_id, action="create")


def rebuild_index(conn: Connection, *, batch_id: int | None = None) -> int:
    """Drop and recreate with lists recomputed from the current row count."""
    return _create_or_rebuild(conn, batch_id=batch_id, action="rebuild")


def reindex(conn: Connection, *, batch_id: int | None = None) -> int:
    """REINDEX in place: refreshes centroid assignments without changing `lists`."""
    rows = _row_count(conn)
    lists = conn.execute(
        text("SELECT lists FROM index_state ORDER BY built_at DESC LIMIT 1")
    ).scalar_one()
    conn.execute(text("SET LOCAL maintenance_work_mem = '512MB'"))
    conn.execute(text(f"REINDEX INDEX {INDEX_NAME}"))
    _record_index_state(conn, lists=lists, rows=rows, batch_id=batch_id, action="reindex")
    conn.commit()
    return lists
