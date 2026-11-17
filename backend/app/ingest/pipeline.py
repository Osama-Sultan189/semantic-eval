"""Shared ingestion path: every batch (real data or chaos) lands here."""

import json
from dataclasses import dataclass

import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.ingest.chunking import chunk_document
from app.ingest.datasets import Document
from app.ingest.embedder import embed_passages_cached


@dataclass(frozen=True)
class ChunkRecord:
    id: str
    doc_id: str
    version: int
    is_current: bool
    chunk_index: int
    content: str
    embedding: np.ndarray


def create_batch(conn: Connection, *, name: str, kind: str, params: dict) -> int:
    row = conn.execute(
        text(
            "INSERT INTO batches (name, kind, params) "
            "VALUES (:name, :kind, CAST(:params AS jsonb)) "
            "RETURNING id"
        ),
        {"name": name, "kind": kind, "params": json.dumps(params)},
    ).one()
    return row.id


def insert_chunk_records(conn: Connection, batch_id: int, records: list[ChunkRecord]) -> None:
    if not records:
        return
    conn.execute(
        text(
            "INSERT INTO document_chunks "
            "(id, doc_id, version, is_current, chunk_index, content, embedding, batch_id) "
            "VALUES (:id, :doc_id, :version, :is_current, :chunk_index, "
            ":content, :embedding, :batch_id) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        [
            {
                "id": r.id,
                "doc_id": r.doc_id,
                "version": r.version,
                "is_current": r.is_current,
                "chunk_index": r.chunk_index,
                "content": r.content,
                "embedding": r.embedding,
                "batch_id": batch_id,
            }
            for r in records
        ],
    )
    conn.execute(
        text("UPDATE batches SET chunk_count = chunk_count + :n WHERE id = :batch_id"),
        {"n": len(records), "batch_id": batch_id},
    )


def ingest_documents(
    conn: Connection,
    documents: list[Document],
    *,
    name: str,
    kind: str,
    params: dict,
    version: int = 1,
    is_current: bool = True,
) -> tuple[int, list[ChunkRecord]]:
    """Chunk, embed and insert a batch of real (non-chaos) documents."""
    chunks = [c for doc in documents for c in chunk_document(doc, version=version)]
    embeddings = embed_passages_cached(name, [c.content for c in chunks])

    batch_id = create_batch(conn, name=name, kind=kind, params=params)
    records = [
        ChunkRecord(
            id=c.id,
            doc_id=c.doc_id,
            version=c.version,
            is_current=is_current,
            chunk_index=c.chunk_index,
            content=c.content,
            embedding=emb,
        )
        for c, emb in zip(chunks, embeddings, strict=True)
    ]
    insert_chunk_records(conn, batch_id, records)
    return batch_id, records
