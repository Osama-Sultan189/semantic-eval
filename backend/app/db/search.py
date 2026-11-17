"""ANN (ivfflat) vs exact (brute-force) kNN search primitives.

Both force a specific plan via session-local GUCs so the two paths are
unambiguous in EXPLAIN output and in behavior under index staleness.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import settings

_SELECT_SQL = (
    "SELECT id, doc_id, version, is_current, batch_id, embedding <=> :q AS distance "
    "FROM document_chunks ORDER BY embedding <=> :q LIMIT :k"
)


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    doc_id: str
    version: int
    is_current: bool
    batch_id: int
    distance: float


@contextmanager
def _fresh_transaction(conn: Connection) -> Iterator[None]:
    # Autobegin may have already opened an implicit transaction on this
    # connection; conn.begin() can't nest on top of it, so close it first.
    if conn.in_transaction():
        conn.commit()
    with conn.begin():
        yield


def _rows_to_hits(rows) -> list[SearchHit]:
    return [
        SearchHit(
            chunk_id=r.id,
            doc_id=r.doc_id,
            version=r.version,
            is_current=r.is_current,
            batch_id=r.batch_id,
            distance=r.distance,
        )
        for r in rows
    ]


def ann_search_batch(
    conn: Connection,
    queries: list[tuple[str, np.ndarray]],
    k: int = 10,
    probes: int | None = None,
) -> dict[str, list[SearchHit]]:
    probes = settings.ivfflat_probes if probes is None else probes
    results: dict[str, list[SearchHit]] = {}
    with _fresh_transaction(conn):
        conn.execute(text("SET LOCAL enable_seqscan = off"))
        conn.execute(text(f"SET LOCAL ivfflat.probes = {int(probes)}"))
        for query_id, embedding in queries:
            rows = conn.execute(text(_SELECT_SQL), {"q": embedding, "k": k}).all()
            results[query_id] = _rows_to_hits(rows)
    return results


def exact_search_batch(
    conn: Connection,
    queries: list[tuple[str, np.ndarray]],
    k: int = 10,
) -> dict[str, list[SearchHit]]:
    results: dict[str, list[SearchHit]] = {}
    with _fresh_transaction(conn):
        conn.execute(text("SET LOCAL enable_indexscan = off"))
        conn.execute(text("SET LOCAL enable_bitmapscan = off"))
        for query_id, embedding in queries:
            rows = conn.execute(text(_SELECT_SQL), {"q": embedding, "k": k}).all()
            results[query_id] = _rows_to_hits(rows)
    return results


def ann_search(
    conn: Connection, query_embedding: np.ndarray, k: int = 10, probes: int | None = None
) -> list[SearchHit]:
    return ann_search_batch(conn, [("_", query_embedding)], k=k, probes=probes)["_"]


def exact_search(conn: Connection, query_embedding: np.ndarray, k: int = 10) -> list[SearchHit]:
    return exact_search_batch(conn, [("_", query_embedding)], k=k)["_"]
