-- Single source of truth for the database schema.
-- Applied by backend/scripts/init_db.py, which runs this idempotently
-- (every statement is IF NOT EXISTS / safe to re-run).

CREATE EXTENSION IF NOT EXISTS vector;

-- Every ingestion is a batch; chaos batches are first-class so every chunk
-- in the system can be traced back to what introduced it.
CREATE TABLE IF NOT EXISTS batches (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('baseline', 'distractor', 'stale', 'shift', 'clean')),
    chunk_count INT NOT NULL DEFAULT 0,
    params      JSONB NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id          TEXT PRIMARY KEY,
    doc_id      TEXT NOT NULL,
    version     INT NOT NULL DEFAULT 1,
    is_current  BOOLEAN NOT NULL DEFAULT TRUE,
    chunk_index INT NOT NULL,
    content     TEXT NOT NULL,
    embedding   vector(384) NOT NULL,
    batch_id    INT NOT NULL REFERENCES batches(id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS document_chunks_doc_id_idx ON document_chunks (doc_id);
CREATE INDEX IF NOT EXISTS document_chunks_batch_id_idx ON document_chunks (batch_id);

CREATE TABLE IF NOT EXISTS gold_queries (
    id        TEXT PRIMARY KEY,
    text      TEXT NOT NULL,
    embedding vector(384) NOT NULL
);

-- SciFact queries can have several relevant docs.
CREATE TABLE IF NOT EXISTS gold_qrels (
    query_id TEXT REFERENCES gold_queries(id),
    doc_id   TEXT NOT NULL,
    PRIMARY KEY (query_id, doc_id)
);
