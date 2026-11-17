"""Recall-decay spike: proves that (a) ingesting out-of-domain content
without reindexing measurably degrades ANN recall on fresh content, and
(b) a reindex recovers it. This gates the whole project - if neither holds
at any reasonable setting, the "diagnose and fix" demo has nothing real
to show.
"""

import sys

import psycopg

from app.config import REPO_ROOT, settings
from app.db.schema import apply_schema, parse_database_url
from app.db.session import get_connection
from app.diagnostics.recall_monitor import measure_ann_recall
from app.index.ivfflat import create_index
from app.index.ivfflat import reindex as reindex_index
from app.ingest.datasets import (
    load_fiqa_corpus_sample,
    load_scifact_corpus,
    load_scifact_gold_queries,
)
from app.ingest.pipeline import ingest_documents
from app.orchestration import insert_gold_queries

PROBE_SETTINGS = [1, 5, 10, 20]
RESULTS_PATH = REPO_ROOT / "docs" / "spike-results.md"


def _reset_database() -> None:
    conn = psycopg.connect(**parse_database_url(settings.database_url), autocommit=True)
    try:
        apply_schema(conn, reset=True)
    finally:
        conn.close()


def _measure_all_probes(conn, label: str) -> list[dict]:
    rows = []
    for probes in PROBE_SETTINGS:
        recall = measure_ann_recall(conn, seed=settings.seed, k=10, probes=probes)
        rows.append({"stage": label, "probes": probes, **recall})
    return rows


def main() -> None:
    print("Resetting database...")
    _reset_database()

    with get_connection() as conn:
        print("Ingesting SciFact baseline...")
        docs = load_scifact_corpus()
        batch_id, records = ingest_documents(
            conn, docs, name="baseline", kind="baseline", params={}
        )
        conn.commit()
        print(f"  {len(docs)} docs -> {len(records)} chunks")

        gold_queries = load_scifact_gold_queries(settings.gold_query_limit, settings.seed)
        insert_gold_queries(conn, gold_queries)
        conn.commit()
        print(f"  {len(gold_queries)} gold queries")

        lists = create_index(conn, batch_id=batch_id)
        print(f"Created IVFFlat index: lists={lists}")

        results = _measure_all_probes(conn, "before_shift")

        print(f"Ingesting FiQA distribution-shift batch (size={settings.shift_batch_size})...")
        shift_docs = load_fiqa_corpus_sample(settings.shift_batch_size, settings.seed)
        shift_batch_id, shift_records = ingest_documents(
            conn,
            shift_docs,
            name="shift-spike",
            kind="shift",
            params={"size": settings.shift_batch_size},
        )
        conn.commit()
        print(f"  {len(shift_docs)} docs -> {len(shift_records)} chunks (no reindex yet)")

        results += _measure_all_probes(conn, "after_shift")

        print("Reindexing...")
        reindex_index(conn, batch_id=shift_batch_id)

        results += _measure_all_probes(conn, "after_reindex")

    _report(results, lists)


def _report(results: list[dict], lists: int) -> None:
    header = f"{'stage':<14}{'probes':>7}{'gold':>8}{'fresh':>8}{'overall':>9}"
    print("\n" + header)
    print("-" * len(header))
    for r in results:
        print(
            f"{r['stage']:<14}{r['probes']:>7}{r['gold']:>8.3f}{r['fresh']:>8.3f}{r['overall']:>9.3f}"
        )

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with RESULTS_PATH.open("w") as f:
        f.write("# Recall-decay spike results\n\n")
        f.write(f"Baseline IVFFlat lists: {lists}\n\n")
        f.write("| stage | probes | gold recall | fresh recall | overall recall |\n")
        f.write("|---|---|---|---|---|\n")
        for r in results:
            f.write(
                f"| {r['stage']} | {r['probes']} | {r['gold']:.3f} | "
                f"{r['fresh']:.3f} | {r['overall']:.3f} |\n"
            )

    default_probes = settings.ivfflat_probes
    before = next(
        r for r in results if r["stage"] == "before_shift" and r["probes"] == default_probes
    )
    after = next(
        r for r in results if r["stage"] == "after_shift" and r["probes"] == default_probes
    )
    reindexed = next(
        r for r in results if r["stage"] == "after_reindex" and r["probes"] == default_probes
    )

    drop = before["fresh"] - after["fresh"]
    print(f"\nAt probes={default_probes}: fresh recall drop after shift = {drop:.3f}")
    print(f"Fresh recall after reindex: {reindexed['fresh']:.3f}")

    if drop < 0.10:
        print(
            "\nGATE FAILED: fresh-probe recall did not drop by >= 0.10 after the shift batch "
            f"at probes={default_probes}. Full sweep is in {RESULTS_PATH}.",
            file=sys.stderr,
        )
        sys.exit(1)
    print(f"\nGATE PASSED. Full sweep written to {RESULTS_PATH}.")


if __name__ == "__main__":
    main()
