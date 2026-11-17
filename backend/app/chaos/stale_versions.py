"""Stale-version chaos: re-ingest fact-perturbed copies of already-current
docs as older, non-current versions - simulating an outdated document
sneaking back into the index.
"""

import random

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.chaos.perturbation import perturb_fact
from app.config import settings
from app.ingest.embedder import embed_passages_cached
from app.ingest.pipeline import ChunkRecord, create_batch, insert_chunk_records

DEFAULT_M_DOCS = 40


def _relevant_doc_ids(conn: Connection) -> list[str]:
    rows = conn.execute(text("SELECT DISTINCT doc_id FROM gold_qrels ORDER BY doc_id")).all()
    return [r.doc_id for r in rows]


def _current_chunks_for_doc(conn: Connection, doc_id: str) -> list[dict]:
    rows = conn.execute(
        text(
            "SELECT chunk_index, content, version FROM document_chunks "
            "WHERE doc_id = :doc_id AND is_current = TRUE ORDER BY chunk_index"
        ),
        {"doc_id": doc_id},
    ).all()
    return [
        {"chunk_index": r.chunk_index, "content": r.content, "version": r.version} for r in rows
    ]


def inject_stale_versions(
    conn: Connection, *, m_docs: int = DEFAULT_M_DOCS, seed: int | None = None
) -> tuple[int, list[ChunkRecord]]:
    seed = settings.seed if seed is None else seed
    rng = random.Random(seed)

    doc_ids = _relevant_doc_ids(conn)
    if len(doc_ids) > m_docs:
        doc_ids = rng.sample(doc_ids, m_docs)

    name = f"stale-{seed}"
    batch_id = create_batch(conn, name=name, kind="stale", params={"m_docs": m_docs, "seed": seed})

    meta: list[tuple[str, int, int]] = []  # (doc_id, stale_version, chunk_index)
    contents: list[str] = []
    for doc_id in doc_ids:
        for chunk in _current_chunks_for_doc(conn, doc_id):
            contents.append(perturb_fact(chunk["content"], rng))
            meta.append((doc_id, chunk["version"] - 1, chunk["chunk_index"]))

    embeddings = embed_passages_cached(name, contents)
    records = [
        ChunkRecord(
            id=f"{doc_id}::v{stale_version}::c{chunk_index}",
            doc_id=doc_id,
            version=stale_version,
            is_current=False,
            chunk_index=chunk_index,
            content=content,
            embedding=embedding,
        )
        for (doc_id, stale_version, chunk_index), content, embedding in zip(
            meta, contents, embeddings, strict=True
        )
    ]
    insert_chunk_records(conn, batch_id, records)
    return batch_id, records
