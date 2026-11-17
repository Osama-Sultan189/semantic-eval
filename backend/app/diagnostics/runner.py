"""Single entry point: produces exactly one eval_snapshots row (plus its
child rows) after every ingest, reindex, or manual trigger."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import settings
from app.diagnostics import alerts
from app.diagnostics.attribution import find_regressions, persist_displacements
from app.diagnostics.benchmarker import persist_eval_results, run_benchmark
from app.diagnostics.recall_monitor import measure_ann_recall
from app.diagnostics.stale_detector import detect_conflicts


def _latest_snapshot_id(conn: Connection) -> int | None:
    row = conn.execute(text("SELECT id FROM eval_snapshots ORDER BY id DESC LIMIT 1")).first()
    return row.id if row else None


def _current_index_lists(conn: Connection) -> int:
    row = conn.execute(text("SELECT lists FROM index_state ORDER BY built_at DESC LIMIT 1")).first()
    return row.lists if row else 0


def _unresolved_stale_conflict_count(conn: Connection) -> int:
    return conn.execute(text("SELECT count(*) FROM stale_conflicts")).scalar_one()


def run_all_diagnostics(conn: Connection, *, trigger: str, batch_id: int | None) -> int:
    prev_snapshot_id = _latest_snapshot_id(conn)

    conflicts_added = 0
    if batch_id is not None:
        conflicts_added = len(detect_conflicts(conn, batch_id))

    benchmark = run_benchmark(conn)
    recall = measure_ann_recall(conn)
    total_chunks = conn.execute(text("SELECT count(*) FROM document_chunks")).scalar_one()

    snapshot_id = conn.execute(
        text(
            "INSERT INTO eval_snapshots "
            "(batch_id, trigger, total_chunks, ivfflat_lists, ivfflat_probes, "
            "mrr_at_10_ann, mrr_at_10_exact, hit_at_10_ann, hit_at_10_exact, "
            "ann_recall_at_10, ann_recall_gold, ann_recall_fresh, "
            "stale_conflict_count, stale_wins_count) "
            "VALUES (:batch_id, :trigger, :total_chunks, :lists, :probes, "
            ":mrr_ann, :mrr_exact, :hit_ann, :hit_exact, "
            ":recall_overall, :recall_gold, :recall_fresh, "
            ":stale_conflict_count, :stale_wins_count) "
            "RETURNING id"
        ),
        {
            "batch_id": batch_id,
            "trigger": trigger,
            "total_chunks": total_chunks,
            "lists": _current_index_lists(conn),
            "probes": settings.ivfflat_probes,
            "mrr_ann": benchmark.mrr_at_10_ann,
            "mrr_exact": benchmark.mrr_at_10_exact,
            "hit_ann": benchmark.hit_at_10_ann,
            "hit_exact": benchmark.hit_at_10_exact,
            "recall_overall": recall["overall"],
            "recall_gold": recall["gold"],
            "recall_fresh": recall["fresh"],
            "stale_conflict_count": _unresolved_stale_conflict_count(conn),
            "stale_wins_count": benchmark.stale_wins_count,
        },
    ).scalar_one()

    persist_eval_results(conn, snapshot_id, benchmark.per_query)

    displacements = []
    if prev_snapshot_id is not None:
        displacements = find_regressions(
            conn, snapshot_id=snapshot_id, prev_snapshot_id=prev_snapshot_id
        )
        persist_displacements(
            conn,
            snapshot_id=snapshot_id,
            prev_snapshot_id=prev_snapshot_id,
            displacements=displacements,
        )

    _raise_alerts(
        conn,
        snapshot_id=snapshot_id,
        prev_snapshot_id=prev_snapshot_id,
        recall_overall=recall["overall"],
        mrr_ann=benchmark.mrr_at_10_ann,
        conflicts_added=conflicts_added,
        displacements=displacements,
    )

    conn.commit()
    return snapshot_id


def _raise_alerts(
    conn: Connection,
    *,
    snapshot_id: int,
    prev_snapshot_id: int | None,
    recall_overall: float,
    mrr_ann: float,
    conflicts_added: int,
    displacements: list,
) -> None:
    if recall_overall < settings.recall_alert_threshold:
        alerts.create_alert(
            conn,
            snapshot_id=snapshot_id,
            type_="index_stale",
            severity="critical",
            message="Index stale: rebuild required",
            details={"ann_recall_at_10": recall_overall},
        )
    else:
        alerts.resolve_open_alerts(conn, type_="index_stale")

    if conflicts_added > settings.stale_alert_min:
        alerts.create_alert(
            conn,
            snapshot_id=snapshot_id,
            type_="stale_conflicts",
            severity="warning",
            message=f"{conflicts_added} stale/duplicate conflicts detected in this batch",
            details={"conflicts_added": conflicts_added},
        )

    if prev_snapshot_id is None:
        return
    prev_mrr = conn.execute(
        text("SELECT mrr_at_10_ann FROM eval_snapshots WHERE id = :id"), {"id": prev_snapshot_id}
    ).scalar_one()
    drop = prev_mrr - mrr_ann
    if drop > settings.mrr_drop_alert:
        culprit_counts: dict[int, int] = {}
        for d in displacements:
            if d.culprit_batch_id is not None:
                culprit_counts[d.culprit_batch_id] = culprit_counts.get(d.culprit_batch_id, 0) + 1
        top_culprits = sorted(culprit_counts.items(), key=lambda kv: kv[1], reverse=True)[:3]
        alerts.create_alert(
            conn,
            snapshot_id=snapshot_id,
            type_="mrr_regression",
            severity="critical",
            message=f"ANN MRR@10 dropped by {drop:.3f}",
            details={
                "top_culprit_batches": [
                    {"batch_id": b, "displaced_queries": c} for b, c in top_culprits
                ]
            },
        )
