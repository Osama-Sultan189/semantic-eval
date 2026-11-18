# semantic-eval-pipeline

A **Vector Search Observability & Regression Attribution System** for a PostgreSQL + pgvector retrieval index.

It is not a chatbot. It is a diagnostic control plane that continuously measures retrieval quality and ANN index health, detects stale document versions and near-duplicates on ingestion, and - when retrieval gets worse - works out *why* and *which ingestion batch* caused it.

## Problem statement

Retrieval quality in a RAG system degrades silently, and for reasons that have nothing to do with the LLM:

- **Content displacement.** New chunks that are semantically close to a query but factually wrong (FAQ pages, marketing copy, badly-OCR'd duplicates) can outrank the correct passage in a dense index, even with zero keyword overlap.
- **Stale document versions.** Re-ingesting an old version of a document - an outdated PDF, a cached crawl - doesn't overwrite the current version; it adds a competitor that can outrank it.
- **ANN index decay.** An IVFFlat (or any clustering-based) index's centroids are computed once, at build time. **Adding data does not move existing vectors or recompute centroids.** As the corpus's distribution shifts away from what the index was built on, approximate search quietly diverges from exact search - invisible unless you measure ANN recall against brute-force kNN directly.
- **Query coverage gaps.** A gold eval set built once, at launch, stops reflecting what users actually ask.

Standard RAG eval tools (see "How this differs" below) measure response quality or embedding drift in aggregate. None of them answer the question an on-call engineer actually has at 2am: *"MRR dropped 0.08 since yesterday - was it the ingestion job that ran at 3pm, or does the index need a rebuild?"* This project exists to answer exactly that, and to prove the answer is right by checking it against exact brute-force search.

## Architecture

```mermaid
flowchart TB
    subgraph ingest["Ingestion"]
        A[BEIR datasets<br/>SciFact / FiQA] --> B[Chunker]
        B --> C[Embedder<br/>bge-small-en-v1.5]
        C --> D[(document_chunks)]
    end

    subgraph chaos["Chaos generators"]
        E[Distractors] --> D
        F[Stale versions] --> D
        G[Distribution shift] --> D
    end

    subgraph index["Index"]
        D --> H[IVFFlat index]
    end

    subgraph diag["Diagnostics (run_all_diagnostics)"]
        H --> I[Benchmarker<br/>ANN vs exact search]
        I --> J[Recall monitor]
        I --> K[Stale/duplicate detector]
        I --> L[Attribution engine]
        J --> M[(eval_snapshots)]
        K --> M
        L --> N[(displacement_logs)]
        J --> O[Alerts]
    end

    subgraph serve["FastAPI + job runner"]
        P[API] --> ingest
        P --> index
        P --> diag
    end

    subgraph ui["React dashboard"]
        Q[KPI strip / timeline / attribution table / embedding map] --> P
    end
```

## Cause classification

When a gold query's ANN rank gets worse between two snapshots, the attribution engine compares it against the *exact* search result for the same query:

| Exact rank | ANN rank | Cause |
|---|---|---|
| unchanged or better | dropped | `index` |
| dropped by about the same amount | dropped | `content` |
| dropped much less than ANN | dropped much more | `both` |
| a non-current version now outranks the current one | - | `stale_version` |

`content`-caused regressions are further traced to a **culprit batch**: the chunks now ranked above the gold chunk in the exact top-10 that weren't above it in the previous snapshot.

## Quickstart

### Prerequisites: PostgreSQL + pgvector (no Docker)

- **macOS:** `brew install postgresql@16 pgvector`
- **Ubuntu/Debian:** `sudo apt install postgresql-16 postgresql-16-pgvector` (PGDG repo)
- **Windows:** the EDB PostgreSQL installer, then build pgvector per its README (`nmake /F Makefile.win`)

> **Note:** on this machine, Postgres 15 was already installed and running, and Homebrew's `pgvector` bottle only ships binaries for Postgres 17/18. We built pgvector 0.8.0 from source against the running Postgres 15 (`PG_CONFIG=.../postgresql@15/bin/pg_config`, overriding `PG_SYSROOT` to a valid installed macOS SDK - the Homebrew Postgres 15 formula had a stale SDK path baked into its build flags). See "Design decisions" below.

### With `make`

```sh
make install     # creates backend/.venv, installs Python + Node deps
make db-init      # creates the app + test databases, applies schema.sql
cp .env.example .env
make api          # http://localhost:8000
make web          # http://localhost:5173, in another terminal
```

### Without `make`

```sh
python3 -m venv backend/.venv
backend/.venv/bin/pip install -e "backend[dev]"
backend/.venv/bin/python backend/scripts/init_db.py   # add --reset to drop and recreate
cp .env.example .env
backend/.venv/bin/uvicorn --app-dir backend app.main:app --reload --port 8000

cd frontend && npm install && npm run dev
```

### Running the spike and demo

```sh
make spike   # go/no-go recall-decay proof -> docs/spike-results.md
make demo    # full degradation -> attribution -> recovery scenario, headless
```

Without `make`: `backend/.venv/bin/python backend/scripts/spike_recall_decay.py` /
`backend/.venv/bin/python backend/scripts/demo_run.py`. Both reset the
database first. If either hangs while downloading the FiQA dataset, prefix
with `HF_HUB_DISABLE_XET=1` (see "Design decisions").

### Linting and tests

```sh
make lint    # ruff check + format --check, then eslint
make test    # pytest (unit always run; integration skipped if TEST_DATABASE_URL is unset)
```

Without `make`: `backend/.venv/bin/ruff check backend && backend/.venv/bin/ruff format --check backend`,
`cd frontend && npm run lint`, and `cd backend && ../backend/.venv/bin/python -m pytest`.

## Results

### Spike: the recall-decay gate passed

At the default `IVFFLAT_LISTS` (`round(sqrt(rows))` = 95) and `IVFFLAT_PROBES=10`, ingesting a 25,000-chunk out-of-domain (FiQA) batch **without** reindexing dropped fresh-probe recall@10 from 0.916 to 0.380 (-0.536, far past the 0.10 gate) and gold-query recall from 0.896 to 0.488. A `REINDEX` recovered both (0.924 and 0.988). Full probe sweep, what we tried, and the caveats (run-to-run variance from pgvector's own k-means RNG; a finer `IVFFLAT_LISTS=500` doesn't show the decay at all) are in `docs/spike-results.md`.

### Demo: the full chained scenario

```
stage           mrr_ann  mrr_exact   recall fresh_recall stale_conf stale_wins
------------------------------------------------------------------------------
baseline          0.659      0.683    0.898        0.880          0          0
distractors       0.627      0.644    0.890        0.880          2          0
stale             0.618      0.633    0.932        0.960         82          9
shift             0.616      0.632    0.918        0.928         82          9
reindex           0.634      0.632    0.978        0.960         82          9
```

What actually happened, honestly:

- **Distractors** dropped both ANN and exact MRR (0.659/0.683 -> 0.627/0.644) and the attribution engine classified 22 of the regressed queries as `content`, 2 as `both` - the intended signature of distractors outranking the real answer.
- **Stale versions** flagged 80 stale/duplicate conflicts and fired a `stale_conflicts` warning alert; 9 queries became `stale_win` (a non-current version outranking the current one), and attribution classified 9 regressions as `stale_version`.
- **Distribution shift**, run after distractors and stale had already perturbed the index, produced only a mild additional change here (fresh recall 0.960 -> 0.928) and did **not** trip the `index_stale` alert (threshold 0.85) in this particular run - unlike the isolated two-stage spike above, where the same shift batch against a *clean* baseline dropped recall by over 0.5. Chaining chaos batches dilutes any single batch's isolated signature; the spike is the controlled version of this experiment for a reason.
- **Reindex** raised overall ANN recall to 0.978 (its best point in the run) and exact MRR was unaffected (exact search never touches the index). It also introduced 16 new `index`-caused and 2 `stale_version`-caused regressions relative to the pre-reindex snapshot - recomputing centroids over a larger, now-mixed corpus helps on average but doesn't help every single query, and the attribution engine reports that honestly rather than only reporting the aggregate improvement.

Reproduce with `make spike` and `make demo` (see "Design decisions" for two environment-specific flags you may need).

## Dashboard

<!-- TODO: screenshots/GIF of the dashboard, once captured locally. -->

## Design decisions and limitations

- **Postgres 15, not 16+.** The prompt that originally specified this project called for Postgres 16+; this machine had 15 already running with other data on it, and pgvector builds fine against 15. We built pgvector from source rather than upgrading Postgres.
- **No upper bound on NumPy.** Pinning `numpy<2.0` (to play safe with older ML libraries) caused pip's resolver to backtrack for a very long time against `pandas`/`sentence-transformers`, which now expect NumPy 2.x. Removed the pin; everything installs cleanly on NumPy 2.
- **`clean` chaos batch not implemented.** The spec describes an optional held-out-SciFact-domain control batch. Implementing it correctly would require holding back a slice of the SciFact corpus from the baseline at ingestion time - but `gold_qrels` references the *entire* SciFact test-split corpus, so holding out any baseline docs orphans whichever gold queries' only relevant document falls in the held-out slice, corrupting the eval. Since the batch is explicitly optional, we skip it rather than silently degrade baseline correctness. `POST /ingest/chaos {"type": "clean"}` returns a 400 explaining this.
- **IVFFlat, not HNSW, and that's deliberate.** IVFFlat's centroids are fixed at build time; HNSW's incremental graph updates would make the chaos scenarios here far less visible. HNSW is reasonable future work for a system that isn't specifically trying to demonstrate index decay.
- **UMAP is visual only.** `transform()` places new points relative to the baseline's layout; no metric is ever computed in 2D. It exists purely so the embedding map can show where a chaos batch landed relative to the baseline.
- **Single in-process job runner.** One job at a time, backed by a `jobs` table, behind a small interface (`app/jobs/runner.py`) so swapping to Celery/RQ later would only touch that module. Sufficient for a single-operator diagnostic tool; not meant to scale to concurrent operators.
- **Synthetic chaos, not real incidents.** Distractors, stale versions and the distribution-shift batch are generated, not scraped from a real failure. They're designed to reproduce the three failure modes in the problem statement as cleanly as possible for a demo, not to be representative of every way retrieval can degrade in production.
- **Stale/duplicate detection uses ANN, not exact, search.** The first draft ran a brute-force exact nearest-neighbour lookup for every chunk in an incoming batch against the whole table - fine for the 80-200-chunk distractor/stale batches, but O(new_chunks x total_chunks) blew up to over a billion distance computations for the 25,000-chunk shift batch and never finished. Near-duplicates are close enough in vector space that ANN search finds them reliably, so `stale_detector.py` uses `ann_search_batch` instead; the recall *measurement* machinery still compares against exact search, since that comparison is the point.
- **`maintenance_work_mem` is raised to 512MB for index build/reindex.** A large enough `IVFFLAT_LISTS` needs more than Postgres' 64MB default for the k-means build (`ProgramLimitExceeded`); `app/index/ivfflat.py` sets it for the duration of that transaction only.
- **Two environment-specific flags you may need.** If `make spike`/`make demo` hang while downloading FiQA, this environment's Hugging Face Hub "xet" fast-transfer client stalled indefinitely; `HF_HUB_DISABLE_XET=1` falls back to plain HTTP and fixed it reliably. Not baked into the Makefile since it's a workaround for one environment, not a general requirement.
- **pgvector's ivfflat build is not seeded by `SEED`.** It uses Postgres' own internal RNG for k-means initialization, which our Python-level seed doesn't reach. Two runs of the spike at identical settings produced recall drops of -0.536 and -0.364 respectively - same direction and rough magnitude, not bit-identical numbers. Documented rather than hidden.

## How this differs from Arize Phoenix / Evidently / Ragas

Those tools focus on embedding drift detection and LLM/RAG *response* evaluation (faithfulness, relevance, hallucination). This project doesn't evaluate generated answers at all - it sits one layer below, at the retrieval index itself, and answers a narrower, more mechanical question: **when retrieval quality drops, is it the content or the index, and which ingestion batch did it?** That requires an exact brute-force baseline to compare ANN search against, and a batch-attribution model that most RAG-eval tooling doesn't have, because they're not designed to reason about ingestion history or index internals at all.
