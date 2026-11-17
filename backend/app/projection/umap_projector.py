"""UMAP projection for the embedding map panel - visual only.

`transform()` places new, possibly out-of-distribution points relative to
the batch-1 (baseline) layout fit once at ingestion time. No metric of any
kind is computed in this 2D space; it exists purely so the dashboard can
show where later batches land relative to the baseline.
"""

import joblib
import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection
from umap import UMAP

from app.config import settings

MODEL_PATH = settings.models_dir / "umap.joblib"


def _seeded_sample(rows: list, seed: int, n: int) -> list:
    if len(rows) <= n:
        return rows
    rng = np.random.default_rng(seed)
    idx = sorted(rng.choice(len(rows), size=n, replace=False))
    return [rows[i] for i in idx]


def _store_points(conn: Connection, ids: list[str], coords: np.ndarray, batch_id: int) -> None:
    if not ids:
        return
    conn.execute(
        text(
            "INSERT INTO umap_points (chunk_id, batch_id, x, y) "
            "VALUES (:chunk_id, :batch_id, :x, :y) "
            "ON CONFLICT (chunk_id) DO UPDATE SET "
            "x = EXCLUDED.x, y = EXCLUDED.y, batch_id = EXCLUDED.batch_id"
        ),
        [
            {"chunk_id": cid, "batch_id": batch_id, "x": float(c[0]), "y": float(c[1])}
            for cid, c in zip(ids, coords, strict=True)
        ],
    )
    conn.commit()


def fit_on_baseline(conn: Connection) -> UMAP:
    rows = conn.execute(
        text(
            "SELECT dc.id, dc.embedding FROM document_chunks dc "
            "JOIN batches b ON b.id = dc.batch_id WHERE b.kind = 'baseline' ORDER BY dc.id"
        )
    ).all()
    sample = _seeded_sample(rows, settings.seed, settings.umap_fit_sample)
    ids = [r.id for r in sample]
    embeddings = np.asarray([r.embedding for r in sample], dtype=np.float32)

    reducer = UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", random_state=settings.seed)
    coords = reducer.fit_transform(embeddings)

    settings.models_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(reducer, MODEL_PATH)

    baseline_batch_id = conn.execute(
        text("SELECT id FROM batches WHERE kind = 'baseline' LIMIT 1")
    ).scalar_one()
    _store_points(conn, ids, coords, baseline_batch_id)
    return reducer


def project_batch(conn: Connection, batch_id: int) -> None:
    if not MODEL_PATH.exists():
        return  # baseline hasn't been fit yet - nothing to project onto
    reducer: UMAP = joblib.load(MODEL_PATH)

    rows = conn.execute(
        text("SELECT id, embedding FROM document_chunks WHERE batch_id = :batch_id ORDER BY id"),
        {"batch_id": batch_id},
    ).all()
    sample = _seeded_sample(rows, settings.seed, settings.umap_batch_sample)
    if not sample:
        return
    ids = [r.id for r in sample]
    embeddings = np.asarray([r.embedding for r in sample], dtype=np.float32)
    coords = reducer.transform(embeddings)
    _store_points(conn, ids, coords, batch_id)
