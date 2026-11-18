"""Stale-version and near-duplicate detection, with threshold calibration.

The similarity threshold is calibrated rather than hardcoded: "how similar
is too similar" depends on the embedding model and the corpus, so we derive
it from the baseline's own near-duplicate-free distribution instead of
guessing a constant.
"""

import json

import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import settings
from app.db.search import ann_search_batch

CALIBRATION_SAMPLE = 200
NEIGHBOR_K = 5


def _sample_baseline_chunks(conn: Connection, seed: int, n: int) -> list:
    rows = conn.execute(
        text(
            "SELECT dc.id, dc.doc_id, dc.embedding FROM document_chunks dc "
            "JOIN batches b ON b.id = dc.batch_id WHERE b.kind = 'baseline' ORDER BY dc.id"
        )
    ).all()
    if len(rows) <= n:
        return rows
    rng = np.random.default_rng(seed)
    idx = sorted(rng.choice(len(rows), size=n, replace=False))
    return [rows[i] for i in idx]


def calibrate_dup_threshold(conn: Connection, *, seed: int | None = None) -> float:
    """Run once, right after the baseline is loaded. Finds each sampled
    chunk's nearest neighbour excluding itself and same-doc chunks, then
    sets the threshold at the 99.9th percentile of that similarity
    distribution (floored), so legitimate near neighbours in the baseline
    don't get flagged once chaos batches start arriving."""
    seed = settings.seed if seed is None else seed
    sample = _sample_baseline_chunks(conn, seed, CALIBRATION_SAMPLE)
    if not sample:
        threshold = settings.dup_threshold_floor
        _store_threshold(conn, threshold, {"sample_size": 0})
        return threshold

    queries = [(r.id, r.embedding) for r in sample]
    doc_by_id = {r.id: r.doc_id for r in sample}
    hits = ann_search_batch(conn, queries, k=NEIGHBOR_K + 1)

    similarities = []
    for chunk_id, _ in queries:
        own_doc = doc_by_id[chunk_id]
        for h in hits[chunk_id]:
            if h.chunk_id == chunk_id or h.doc_id == own_doc:
                continue
            similarities.append(1.0 - h.distance)
            break

    if similarities:
        threshold = max(float(np.percentile(similarities, 99.9)), settings.dup_threshold_floor)
    else:
        threshold = settings.dup_threshold_floor

    _store_threshold(
        conn,
        threshold,
        {
            "sample_size": len(similarities),
            "p50": float(np.percentile(similarities, 50)) if similarities else None,
            "p99": float(np.percentile(similarities, 99)) if similarities else None,
        },
    )
    return threshold


def _store_threshold(conn: Connection, threshold: float, details: dict) -> None:
    conn.execute(
        text(
            "INSERT INTO calibration (key, value, details) "
            "VALUES ('dup_threshold', :value, CAST(:details AS jsonb)) "
            "ON CONFLICT (key) DO UPDATE SET "
            "value = EXCLUDED.value, details = EXCLUDED.details, updated_at = now()"
        ),
        {"value": threshold, "details": json.dumps(details)},
    )
    conn.commit()


def get_dup_threshold(conn: Connection) -> float:
    row = conn.execute(text("SELECT value FROM calibration WHERE key = 'dup_threshold'")).first()
    return row.value if row is not None else settings.dup_threshold_floor


def detect_conflicts(conn: Connection, batch_id: int) -> list[dict]:
    """For every chunk in `batch_id`, find its approximate nearest neighbour
    among chunks from *other* batches and flag stale-version / near-duplicate
    conflicts above the calibrated threshold. ANN (not brute-force exact
    search) is what keeps this tractable for large incoming batches - near-
    duplicates are close enough in vector space that approximate search
    finds them reliably."""
    threshold = get_dup_threshold(conn)

    new_rows = conn.execute(
        text("SELECT id, doc_id, embedding FROM document_chunks WHERE batch_id = :batch_id"),
        {"batch_id": batch_id},
    ).all()
    if not new_rows:
        return []

    queries = [(r.id, r.embedding) for r in new_rows]
    doc_by_id = {r.id: r.doc_id for r in new_rows}
    hits = ann_search_batch(conn, queries, k=NEIGHBOR_K)

    conflicts = []
    for chunk_id, _ in queries:
        own_doc = doc_by_id[chunk_id]
        for h in hits[chunk_id]:
            if h.batch_id == batch_id:
                continue  # same incoming batch - not a conflict with existing data
            similarity = 1.0 - h.distance
            if similarity < threshold:
                break  # hits are distance-sorted; nothing closer remains
            kind = "stale_version" if h.doc_id == own_doc else "near_duplicate"
            conflicts.append(
                {
                    "batch_id": batch_id,
                    "new_chunk_id": chunk_id,
                    "existing_chunk_id": h.chunk_id,
                    "similarity": similarity,
                    "kind": kind,
                }
            )
            break

    if conflicts:
        conn.execute(
            text(
                "INSERT INTO stale_conflicts "
                "(batch_id, new_chunk_id, existing_chunk_id, similarity, kind) "
                "VALUES (:batch_id, :new_chunk_id, :existing_chunk_id, :similarity, :kind)"
            ),
            conflicts,
        )
        conn.commit()
    return conflicts
