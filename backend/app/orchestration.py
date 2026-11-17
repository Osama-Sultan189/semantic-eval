"""High-level flows shared by the API layer, the spike script, and the demo
script, so "ingest a baseline" or "inject chaos and re-diagnose" means
exactly the same sequence of steps everywhere.
"""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.chaos.distractors import inject_distractors
from app.chaos.distribution_shift import inject_distribution_shift
from app.chaos.stale_versions import inject_stale_versions
from app.config import settings
from app.diagnostics.runner import run_all_diagnostics
from app.diagnostics.stale_detector import calibrate_dup_threshold
from app.index.ivfflat import create_index, rebuild_index
from app.index.ivfflat import reindex as reindex_index
from app.ingest.datasets import GoldQuery, load_scifact_corpus, load_scifact_gold_queries
from app.ingest.embedder import embed_queries
from app.ingest.pipeline import ingest_documents
from app.projection.umap_projector import fit_on_baseline, project_batch

CHAOS_TYPES = {"distractor", "stale", "shift"}


def _insert_gold_queries(conn: Connection, gold_queries: list[GoldQuery]) -> None:
    embeddings = embed_queries([q.text for q in gold_queries])
    conn.execute(
        text(
            "INSERT INTO gold_queries (id, text, embedding) VALUES (:id, :text, :embedding) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        [
            {"id": q.query_id, "text": q.text, "embedding": emb}
            for q, emb in zip(gold_queries, embeddings, strict=True)
        ],
    )
    conn.execute(
        text(
            "INSERT INTO gold_qrels (query_id, doc_id) VALUES (:query_id, :doc_id) "
            "ON CONFLICT DO NOTHING"
        ),
        [
            {"query_id": q.query_id, "doc_id": doc_id}
            for q in gold_queries
            for doc_id in q.relevant_doc_ids
        ],
    )


def ingest_baseline(conn: Connection) -> dict:
    docs = load_scifact_corpus()
    batch_id, records = ingest_documents(conn, docs, name="baseline", kind="baseline", params={})
    conn.commit()

    gold_queries = load_scifact_gold_queries(settings.gold_query_limit, settings.seed)
    _insert_gold_queries(conn, gold_queries)
    conn.commit()

    create_index(conn, batch_id=batch_id)
    calibrate_dup_threshold(conn)
    fit_on_baseline(conn)

    snapshot_id = run_all_diagnostics(conn, trigger="ingest", batch_id=batch_id)
    return {"batch_id": batch_id, "chunk_count": len(records), "snapshot_id": snapshot_id}


def ingest_chaos(
    conn: Connection, *, chaos_type: str, size: int | None = None, seed: int | None = None
) -> dict:
    if chaos_type == "distractor":
        kwargs = {"seed": seed} if size is None else {"n_queries": size, "seed": seed}
        batch_id, records = inject_distractors(conn, **kwargs)
    elif chaos_type == "stale":
        kwargs = {"seed": seed} if size is None else {"m_docs": size, "seed": seed}
        batch_id, records = inject_stale_versions(conn, **kwargs)
    elif chaos_type == "shift":
        batch_id, records = inject_distribution_shift(conn, size=size, seed=seed)
    else:
        raise ValueError(f"unknown chaos type: {chaos_type!r}; expected one of {CHAOS_TYPES}")
    conn.commit()

    project_batch(conn, batch_id)
    snapshot_id = run_all_diagnostics(conn, trigger="ingest", batch_id=batch_id)
    return {"batch_id": batch_id, "chunk_count": len(records), "snapshot_id": snapshot_id}


def reindex(conn: Connection, *, mode: str) -> dict:
    if mode == "reindex":
        lists = reindex_index(conn)
    elif mode == "rebuild":
        lists = rebuild_index(conn)
    else:
        raise ValueError(f"unknown reindex mode: {mode!r}; expected 'reindex' or 'rebuild'")

    snapshot_id = run_all_diagnostics(conn, trigger="reindex", batch_id=None)
    return {"lists": lists, "snapshot_id": snapshot_id}
