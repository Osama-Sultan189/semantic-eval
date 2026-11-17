"""ANN Recall@10 vs exact kNN, probed with gold queries plus fresh content.

Fresh probes matter because gold queries only test retrieval against
content the index was built on; a batch ingested after index creation has
no gold queries of its own, so without fresh probes a stale ivfflat index
could look perfectly healthy while failing on everything new.
"""

import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import settings
from app.db.search import ann_search_batch, exact_search_batch
from app.diagnostics.metrics import recall_at_k

N_GOLD_PROBES = 25
N_FRESH_PROBES = 25
FRESH_PROBE_NOISE_SCALE = 0.05


def _latest_probe_batch_id(conn: Connection) -> int:
    row = conn.execute(
        text("SELECT id FROM batches WHERE kind != 'baseline' ORDER BY id DESC LIMIT 1")
    ).first()
    if row is not None:
        return row.id
    return conn.execute(text("SELECT id FROM batches WHERE kind = 'baseline' LIMIT 1")).one().id


def _seeded_subset(rows: list, seed: int, n: int) -> list:
    if len(rows) <= n:
        return rows
    rng = np.random.default_rng(seed)
    idx = sorted(rng.choice(len(rows), size=n, replace=False))
    return [rows[i] for i in idx]


def _gold_probe_queries(conn: Connection, seed: int) -> list[tuple[str, np.ndarray]]:
    rows = conn.execute(text("SELECT id, embedding FROM gold_queries ORDER BY id")).all()
    rows = _seeded_subset(rows, seed, N_GOLD_PROBES)
    return [(r.id, r.embedding) for r in rows]


def _fresh_probe_queries(conn: Connection, seed: int) -> list[tuple[str, np.ndarray]]:
    batch_id = _latest_probe_batch_id(conn)
    rows = conn.execute(
        text("SELECT id, embedding FROM document_chunks WHERE batch_id = :batch_id ORDER BY id"),
        {"batch_id": batch_id},
    ).all()
    if not rows:
        return []
    rows = _seeded_subset(rows, seed + 1, N_FRESH_PROBES)

    rng = np.random.default_rng(seed + 2)
    probes = []
    for r in rows:
        base = np.asarray(r.embedding, dtype=np.float32)
        noisy = base + rng.normal(scale=FRESH_PROBE_NOISE_SCALE, size=base.shape).astype(np.float32)
        noisy = noisy / np.linalg.norm(noisy)
        probes.append((f"fresh::{r.id}", noisy))
    return probes


def measure_ann_recall(
    conn: Connection, *, seed: int | None = None, k: int = 10, probes: int | None = None
) -> dict[str, float]:
    seed = settings.seed if seed is None else seed
    gold_probes = _gold_probe_queries(conn, seed)
    fresh_probes = _fresh_probe_queries(conn, seed)
    all_probes = gold_probes + fresh_probes
    if not all_probes:
        return {"overall": 0.0, "gold": 0.0, "fresh": 0.0}

    ann = ann_search_batch(conn, all_probes, k=k, probes=probes)
    exact = exact_search_batch(conn, all_probes, k=k)

    def recall_for(ids: list[str]) -> float:
        if not ids:
            return 0.0
        scores = [
            recall_at_k([h.chunk_id for h in ann[qid]], [h.chunk_id for h in exact[qid]], k=k)
            for qid in ids
        ]
        return sum(scores) / len(scores)

    gold_ids = [qid for qid, _ in gold_probes]
    fresh_ids = [qid for qid, _ in fresh_probes]
    return {
        "overall": recall_for(gold_ids + fresh_ids),
        "gold": recall_for(gold_ids),
        "fresh": recall_for(fresh_ids),
    }
