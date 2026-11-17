# Architecture

## Data flow per endpoint

**`POST /ingest/baseline`**
1. Load the SciFact corpus (BeIR/scifact, cached under `data/cache/`).
2. Chunk + embed + insert as `batches.kind='baseline'`.
3. Load gold queries + qrels (seeded sample of the SciFact test split), embed queries, insert into `gold_queries` / `gold_qrels`.
4. Create the IVFFlat index (`lists = round(sqrt(rows))`), recording `index_state`.
5. Calibrate the near-duplicate similarity threshold from the baseline's own nearest-neighbour distribution (`calibration`).
6. Fit the UMAP projector on a seeded baseline sample, persist it, and project the baseline into `umap_points`.
7. Run diagnostics (`trigger='ingest'`), producing the first `eval_snapshots` row.

**`POST /ingest/chaos`**
1. Generate the requested chaos batch (distractor / stale / shift), seeded and size-configurable.
2. Insert through the same `ingest_documents` / `insert_chunk_records` path real data uses.
3. Project the new batch's embeddings through the already-fit UMAP model.
4. Run diagnostics (`trigger='ingest'`), which also runs stale/near-duplicate detection for this batch and compares against the previous snapshot to attribute any regressions.

**`POST /index/reindex`**
1. `mode='reindex'` runs `REINDEX INDEX` in place (same `lists`, refreshed centroids).
2. `mode='rebuild'` drops and recreates the index with `lists` recomputed from the current row count.
3. Either way, records `index_state` and runs diagnostics (`trigger='reindex'`, no `batch_id`).

**`POST /diagnostics/run`** - re-runs the same diagnostics pipeline on demand (`trigger='manual'`), without any ingestion or index change.

**`GET /dashboard/state`** - one read-mostly query fan-out: latest snapshot, full snapshot history (joined with batch name/kind for the timeline), open alerts, latest displacement rows (joined with gold-chunk and top-culprit-chunk content for the snippet comparison), batch list, calibration values, and the most recent job.

**`GET /umap`** - the persisted 2D projection, joined with batch kind for coloring.

## Snapshot lifecycle

Every ingestion or reindex produces **exactly one** `eval_snapshots` row:

1. **Benchmark** - every gold query runs through both `ann_search` and `exact_search`; per-query ranks and top-10s land in `eval_results`.
2. **Recall probe** - 25 seeded gold queries + 25 fresh probes (noised embeddings of chunks from the newest batch) measure ANN vs exact recall@10, split into gold/fresh/overall.
3. **Stale/duplicate detection** - runs only when the snapshot is tied to a batch; flags conflicts above the calibrated threshold.
4. **Attribution** - if there's a previous snapshot, every query whose ANN rank got worse is classified (`content` / `index` / `both` / `stale_version`) and, for content-driven regressions, traced to the batch whose chunks newly displaced the gold chunk in the *exact* top-10.
5. **Alerts** - index staleness (recall below threshold), stale-conflict volume, and MRR regression are each raised/resolved independently.

All of this is one function, `run_all_diagnostics(conn, trigger, batch_id)`, so "what happens after an ingest" and "what happens after a reindex" can never drift apart.

## Why IVFFlat, not HNSW

IVFFlat's centroids are fixed at build time and only move on `REINDEX`/rebuild. That's a deliberate choice: it's exactly the staleness mechanism this project exists to diagnose. HNSW's incremental graph updates would make the same chaos batches far less likely to visibly degrade recall, which would undercut the whole demo. See the README's "Design decisions and limitations" for more on this trade-off.
