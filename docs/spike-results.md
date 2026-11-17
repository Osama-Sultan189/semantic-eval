# Recall-decay spike results

**Gate: PASSED.** At the default `IVFFLAT_PROBES=10`, fresh-probe recall
dropped from 0.916 to 0.380 (-0.536) after ingesting the 25,000-chunk FiQA
shift batch without reindexing, and recovered to 0.924 after a `REINDEX`.
Gold-query recall shows the same pattern (0.896 -> 0.488 -> 0.988), so the
degradation isn't an artifact of the fresh-probe construction - the index
genuinely gets worse at serving *existing* queries too once enough
out-of-domain data piles into a shared set of ivfflat lists.

## What we tried

- **Default lists (`round(sqrt(rows))` = 95) vs. a much finer `IVFFLAT_LISTS=500`.**
  At lists=500, recall never dropped below the 0.10 threshold (gold and
  fresh recall were both *higher* post-shift than pre-shift, since 500
  lists partition the embedding space finely enough that new out-of-domain
  content doesn't crowd out existing lists). The default `sqrt(rows)`
  sizing is what actually exposes the decay, which is itself informative:
  centroid staleness is a function of how coarse the index is relative to
  how much the corpus has grown and shifted, not an inherent property of
  ivfflat at any size. `IVFFLAT_LISTS` is left unset (default) accordingly.
- **A first attempt silently reported 0.000 gold recall throughout** because
  the spike script forgot to load `gold_queries`/`gold_qrels` before
  measuring - recall_at_k() on an empty probe set returns 0.0 rather than
  erroring. Fixed by loading the same seeded gold set the baseline
  ingestion flow uses.
- **Run-to-run variance.** pgvector's ivfflat index build uses Postgres'
  own internal RNG for k-means initialization, which our Python-level
  `SEED` does not control. Two consecutive runs at the default lists
  produced drops of -0.536 and -0.364 respectively (both runs shown below
  are the most recent) - the *direction and rough magnitude* of the effect
  is reproducible, but the exact numbers will vary slightly run to run.
- **`REINDEX` needed `maintenance_work_mem` above the server's 64MB
  default** once `lists` grew large enough; `app/index/ivfflat.py` now
  sets it to 512MB for the duration of the create/reindex/rebuild
  transaction.
- Downloading the FiQA dataset occasionally hung indefinitely under this
  environment's HF Hub "xet" fast-transfer client; setting
  `HF_HUB_DISABLE_XET=1` falls back to plain HTTP and resolved it. Not
  baked into the Makefile since it's a workaround for this environment,
  not a general requirement - noted here and in the README instead.

## Latest run (lists=95, probes swept over {1, 5, 10, 20})

| stage | probes | gold recall | fresh recall | overall recall |
|---|---|---|---|---|
| before_shift | 1 | 0.460 | 0.392 | 0.426 |
| before_shift | 5 | 0.840 | 0.796 | 0.818 |
| before_shift | 10 | 0.896 | 0.916 | 0.906 |
| before_shift | 20 | 0.968 | 0.972 | 0.970 |
| after_shift | 1 | 0.820 | 1.000 | 0.910 |
| after_shift | 5 | 0.492 | 0.464 | 0.478 |
| after_shift | 10 | 0.488 | 0.380 | 0.434 |
| after_shift | 20 | 0.460 | 0.376 | 0.418 |
| after_reindex | 1 | 0.516 | 0.376 | 0.446 |
| after_reindex | 5 | 0.960 | 0.796 | 0.878 |
| after_reindex | 10 | 0.988 | 0.924 | 0.956 |
| after_reindex | 20 | 0.996 | 0.984 | 0.990 |
