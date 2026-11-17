import numpy as np
import pytest
from sqlalchemy import text

from app.db.search import ann_search, exact_search
from app.index.ivfflat import create_index
from app.ingest.pipeline import ChunkRecord, create_batch, insert_chunk_records

SEED = 42
N_CHUNKS = 200
DIM = 384


@pytest.fixture()
def seeded_chunks(db_connection):
    rng = np.random.default_rng(SEED)
    embeddings = rng.normal(size=(N_CHUNKS, DIM)).astype(np.float32)
    embeddings /= np.linalg.norm(embeddings, axis=1, keepdims=True)

    batch_id = create_batch(db_connection, name="fixture", kind="baseline", params={})
    records = [
        ChunkRecord(
            id=f"doc{i}::v1::c0",
            doc_id=f"doc{i}",
            version=1,
            is_current=True,
            chunk_index=0,
            content=f"fixture chunk {i}",
            embedding=embeddings[i],
        )
        for i in range(N_CHUNKS)
    ]
    insert_chunk_records(db_connection, batch_id, records)
    db_connection.commit()
    create_index(db_connection, batch_id=batch_id)
    return embeddings


def test_exact_search_matches_numpy_bruteforce(db_connection, seeded_chunks):
    embeddings = seeded_chunks
    query = embeddings[0]
    # Cosine distance for unit vectors reduces to 1 - dot product.
    distances = 1.0 - embeddings @ query
    expected_ids = {f"doc{i}::v1::c0" for i in np.argsort(distances)[:10]}

    hits = exact_search(db_connection, query, k=10)
    assert {h.chunk_id for h in hits} == expected_ids


def test_ann_search_returns_hits(db_connection, seeded_chunks):
    query = seeded_chunks[0]
    hits = ann_search(db_connection, query, k=10, probes=N_CHUNKS)
    assert len(hits) == 10
    # With probes covering every list, ANN should agree with exact search here.
    exact_ids = {h.chunk_id for h in exact_search(db_connection, query, k=10)}
    assert {h.chunk_id for h in hits} == exact_ids


def _explain_text(db_connection, setup_sql: list[str], query: np.ndarray) -> str:
    with db_connection.begin():
        for sql in setup_sql:
            db_connection.execute(text(sql))
        rows = db_connection.execute(
            text("EXPLAIN SELECT id FROM document_chunks ORDER BY embedding <=> :q LIMIT 10"),
            {"q": query},
        ).all()
    return "\n".join(row[0] for row in rows).lower()


def test_ann_plan_uses_ivfflat_index(db_connection, seeded_chunks):
    plan = _explain_text(
        db_connection,
        ["SET LOCAL enable_seqscan = off", "SET LOCAL ivfflat.probes = 10"],
        seeded_chunks[0],
    )
    assert "ivfflat" in plan or "index scan" in plan
    assert "seq scan" not in plan


def test_exact_plan_uses_seq_scan(db_connection, seeded_chunks):
    plan = _explain_text(
        db_connection,
        ["SET LOCAL enable_indexscan = off", "SET LOCAL enable_bitmapscan = off"],
        seeded_chunks[0],
    )
    assert "seq scan" in plan
