"""Scripted end-to-end demo: baseline -> distractors -> stale versions ->
distribution shift -> reindex. Prints each stage's snapshot metrics so the
whole degradation -> attribution -> recovery story is visible in one run.
"""

import psycopg
from sqlalchemy import text

from app.config import settings
from app.db.schema import apply_schema, parse_database_url
from app.db.session import get_connection
from app.orchestration import ingest_baseline, ingest_chaos, reindex


def _reset_database() -> None:
    conn = psycopg.connect(**parse_database_url(settings.database_url), autocommit=True)
    try:
        apply_schema(conn, reset=True)
    finally:
        conn.close()


def _snapshot_summary(conn, snapshot_id: int) -> dict:
    row = conn.execute(
        text("SELECT * FROM eval_snapshots WHERE id = :id"), {"id": snapshot_id}
    ).one()
    return dict(row._mapping)


def main() -> None:
    print("Resetting database...")
    _reset_database()

    stages: list[tuple[str, dict]] = []

    with get_connection() as conn:
        print("\n=== baseline ===")
        result = ingest_baseline(conn)
        stages.append(("baseline", _snapshot_summary(conn, result["snapshot_id"])))

        print("\n=== distractors ===")
        result = ingest_chaos(conn, chaos_type="distractor")
        stages.append(("distractors", _snapshot_summary(conn, result["snapshot_id"])))

        print("\n=== stale versions ===")
        result = ingest_chaos(conn, chaos_type="stale")
        stages.append(("stale", _snapshot_summary(conn, result["snapshot_id"])))

        print("\n=== distribution shift ===")
        result = ingest_chaos(conn, chaos_type="shift")
        stages.append(("shift", _snapshot_summary(conn, result["snapshot_id"])))

        print("\n=== reindex ===")
        result = reindex(conn, mode="reindex")
        stages.append(("reindex", _snapshot_summary(conn, result["snapshot_id"])))

    _print_summary(stages)


def _print_summary(stages: list[tuple[str, dict]]) -> None:
    header = (
        f"{'stage':<14}{'mrr_ann':>9}{'mrr_exact':>11}{'recall':>9}"
        f"{'fresh_recall':>13}{'stale_conf':>11}{'stale_wins':>11}"
    )
    print("\n" + header)
    print("-" * len(header))
    for name, s in stages:
        print(
            f"{name:<14}{s['mrr_at_10_ann']:>9.3f}{s['mrr_at_10_exact']:>11.3f}"
            f"{s['ann_recall_at_10']:>9.3f}{s['ann_recall_fresh']:>13.3f}"
            f"{s['stale_conflict_count']:>11}{s['stale_wins_count']:>11}"
        )


if __name__ == "__main__":
    main()
