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

CREATE TABLE IF NOT EXISTS eval_snapshots (
    id                   SERIAL PRIMARY KEY,
    batch_id             INT REFERENCES batches(id),
    trigger              TEXT NOT NULL CHECK (trigger IN ('ingest', 'reindex', 'manual')),
    total_chunks         INT NOT NULL,
    ivfflat_lists        INT NOT NULL,
    ivfflat_probes       INT NOT NULL,
    mrr_at_10_ann        DOUBLE PRECISION NOT NULL,
    mrr_at_10_exact      DOUBLE PRECISION NOT NULL,
    hit_at_10_ann        DOUBLE PRECISION NOT NULL,
    hit_at_10_exact      DOUBLE PRECISION NOT NULL,
    ann_recall_at_10     DOUBLE PRECISION NOT NULL,
    ann_recall_gold      DOUBLE PRECISION NOT NULL,
    ann_recall_fresh     DOUBLE PRECISION NOT NULL,
    stale_conflict_count INT NOT NULL,
    stale_wins_count     INT NOT NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Per-query ranks per snapshot; required for attribution.
CREATE TABLE IF NOT EXISTS eval_results (
    snapshot_id     INT REFERENCES eval_snapshots(id) ON DELETE CASCADE,
    query_id        TEXT REFERENCES gold_queries(id),
    ann_gold_rank   INT,
    exact_gold_rank INT,
    ann_top10       TEXT[] NOT NULL,
    exact_top10     TEXT[] NOT NULL,
    stale_win       BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (snapshot_id, query_id)
);

CREATE TABLE IF NOT EXISTS displacement_logs (
    id                SERIAL PRIMARY KEY,
    snapshot_id       INT REFERENCES eval_snapshots(id) ON DELETE CASCADE,
    prev_snapshot_id  INT REFERENCES eval_snapshots(id),
    query_id          TEXT REFERENCES gold_queries(id),
    gold_doc_id       TEXT NOT NULL,
    gold_chunk_id     TEXT,
    old_ann_rank      INT,
    new_ann_rank      INT,
    old_exact_rank    INT,
    new_exact_rank    INT,
    cause             TEXT NOT NULL CHECK (cause IN ('content', 'index', 'both', 'stale_version')),
    culprit_batch_id  INT REFERENCES batches(id),
    culprit_chunk_ids TEXT[],
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS stale_conflicts (
    id                SERIAL PRIMARY KEY,
    batch_id          INT REFERENCES batches(id),
    new_chunk_id      TEXT REFERENCES document_chunks(id),
    existing_chunk_id TEXT REFERENCES document_chunks(id),
    similarity        DOUBLE PRECISION NOT NULL,
    kind              TEXT NOT NULL CHECK (kind IN ('stale_version', 'near_duplicate')),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS alerts (
    id          SERIAL PRIMARY KEY,
    snapshot_id INT REFERENCES eval_snapshots(id),
    type        TEXT NOT NULL,
    severity    TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    message     TEXT NOT NULL,
    details     JSONB NOT NULL DEFAULT '{}',
    resolved_at TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS index_state (
    id                SERIAL PRIMARY KEY,
    index_name        TEXT NOT NULL,
    lists             INT NOT NULL,
    built_on_rows     INT NOT NULL,
    built_after_batch INT REFERENCES batches(id),
    action            TEXT NOT NULL CHECK (action IN ('create', 'reindex', 'rebuild')),
    built_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS calibration (
    key        TEXT PRIMARY KEY,
    value      DOUBLE PRECISION NOT NULL,
    details    JSONB NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS jobs (
    id          UUID PRIMARY KEY,
    type        TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    params      JSONB NOT NULL DEFAULT '{}',
    result      JSONB,
    error       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS umap_points (
    chunk_id TEXT PRIMARY KEY REFERENCES document_chunks(id) ON DELETE CASCADE,
    batch_id INT REFERENCES batches(id),
    x        DOUBLE PRECISION NOT NULL,
    y        DOUBLE PRECISION NOT NULL
);
