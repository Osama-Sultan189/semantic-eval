"""Regression attribution: classify why a query got worse, and find the
batch that caused it.

The pure classification/culprit functions take plain values so they're
unit-testable with hand-built fixtures; the orchestration below is the
only part that touches the database.
"""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection

# One past the last top-10 position; stands in for "absent from the top-10"
# so rank arithmetic (deltas) works uniformly whether or not a rank exists.
SENTINEL_RANK = 11

# Ranks within this many positions of each other count as "about the same"
# magnitude of regression - the line between 'content' and 'both'.
CONTENT_VS_INDEX_TOLERANCE = 1


def _effective_rank(rank: int | None) -> int:
    return rank if rank is not None else SENTINEL_RANK


def is_regression(old_ann_rank: int | None, new_ann_rank: int | None) -> bool:
    return _effective_rank(new_ann_rank) > _effective_rank(old_ann_rank)


def classify_cause(
    *,
    old_ann_rank: int | None,
    new_ann_rank: int | None,
    old_exact_rank: int | None,
    new_exact_rank: int | None,
    was_stale_win: bool,
    is_stale_win: bool,
) -> str:
    if is_stale_win and not was_stale_win:
        return "stale_version"

    ann_delta = _effective_rank(new_ann_rank) - _effective_rank(old_ann_rank)
    exact_delta = _effective_rank(new_exact_rank) - _effective_rank(old_exact_rank)

    if exact_delta <= 0:
        return "index"
    if ann_delta - exact_delta > CONTENT_VS_INDEX_TOLERANCE:
        return "both"
    return "content"


def culprit_chunks(
    old_exact_top10: list[str],
    old_exact_gold_rank: int | None,
    new_exact_top10: list[str],
    new_exact_gold_rank: int | None,
) -> list[str]:
    """Chunks now ranked above the gold chunk in the exact top-10 that
    weren't above it in the previous snapshot's exact top-10."""
    new_cutoff = (
        new_exact_gold_rank - 1 if new_exact_gold_rank is not None else len(new_exact_top10)
    )
    old_cutoff = (
        old_exact_gold_rank - 1 if old_exact_gold_rank is not None else len(old_exact_top10)
    )
    above_before = set(old_exact_top10[:old_cutoff])
    return [c for c in new_exact_top10[:new_cutoff] if c not in above_before]


@dataclass(frozen=True)
class Displacement:
    query_id: str
    gold_doc_id: str
    gold_chunk_id: str | None
    old_ann_rank: int | None
    new_ann_rank: int | None
    old_exact_rank: int | None
    new_exact_rank: int | None
    cause: str
    culprit_batch_id: int | None
    culprit_chunk_ids: list[str]


def _load_qrels(conn: Connection) -> dict[str, set[str]]:
    rows = conn.execute(text("SELECT query_id, doc_id FROM gold_qrels")).all()
    out: dict[str, set[str]] = {}
    for r in rows:
        out.setdefault(r.query_id, set()).add(r.doc_id)
    return out


def _load_chunk_info(conn: Connection, chunk_ids: set[str]) -> dict[str, tuple[str, int]]:
    if not chunk_ids:
        return {}
    rows = conn.execute(
        text("SELECT id, doc_id, batch_id FROM document_chunks WHERE id = ANY(:ids)"),
        {"ids": list(chunk_ids)},
    ).all()
    return {r.id: (r.doc_id, r.batch_id) for r in rows}


def find_regressions(
    conn: Connection, *, snapshot_id: int, prev_snapshot_id: int
) -> list[Displacement]:
    old_rows = {
        r.query_id: r
        for r in conn.execute(
            text("SELECT * FROM eval_results WHERE snapshot_id = :sid"), {"sid": prev_snapshot_id}
        ).all()
    }
    new_rows = conn.execute(
        text("SELECT * FROM eval_results WHERE snapshot_id = :sid"), {"sid": snapshot_id}
    ).all()
    qrels = _load_qrels(conn)

    chunk_ids: set[str] = set()
    for r in new_rows:
        chunk_ids.update(r.exact_top10)
    for r in old_rows.values():
        chunk_ids.update(r.exact_top10)
    chunk_info = _load_chunk_info(conn, chunk_ids)

    displacements = []
    for new_row in new_rows:
        old_row = old_rows.get(new_row.query_id)
        if old_row is None or not is_regression(old_row.ann_gold_rank, new_row.ann_gold_rank):
            continue

        cause = classify_cause(
            old_ann_rank=old_row.ann_gold_rank,
            new_ann_rank=new_row.ann_gold_rank,
            old_exact_rank=old_row.exact_gold_rank,
            new_exact_rank=new_row.exact_gold_rank,
            was_stale_win=old_row.stale_win,
            is_stale_win=new_row.stale_win,
        )
        culprits = culprit_chunks(
            list(old_row.exact_top10),
            old_row.exact_gold_rank,
            list(new_row.exact_top10),
            new_row.exact_gold_rank,
        )
        culprit_batch_id = chunk_info[culprits[0]][1] if culprits else None

        relevant = qrels.get(new_row.query_id, set())
        gold_doc_id = next(iter(relevant), "")
        gold_chunk_id = next(
            (cid for cid in new_row.exact_top10 if chunk_info.get(cid, ("", None))[0] in relevant),
            None,
        )

        displacements.append(
            Displacement(
                query_id=new_row.query_id,
                gold_doc_id=gold_doc_id,
                gold_chunk_id=gold_chunk_id,
                old_ann_rank=old_row.ann_gold_rank,
                new_ann_rank=new_row.ann_gold_rank,
                old_exact_rank=old_row.exact_gold_rank,
                new_exact_rank=new_row.exact_gold_rank,
                cause=cause,
                culprit_batch_id=culprit_batch_id,
                culprit_chunk_ids=culprits,
            )
        )
    return displacements


def persist_displacements(
    conn: Connection,
    *,
    snapshot_id: int,
    prev_snapshot_id: int,
    displacements: list[Displacement],
) -> None:
    if not displacements:
        return
    conn.execute(
        text(
            "INSERT INTO displacement_logs "
            "(snapshot_id, prev_snapshot_id, query_id, gold_doc_id, gold_chunk_id, "
            "old_ann_rank, new_ann_rank, old_exact_rank, new_exact_rank, cause, "
            "culprit_batch_id, culprit_chunk_ids) "
            "VALUES (:snapshot_id, :prev_snapshot_id, :query_id, :gold_doc_id, :gold_chunk_id, "
            ":old_ann_rank, :new_ann_rank, :old_exact_rank, :new_exact_rank, :cause, "
            ":culprit_batch_id, :culprit_chunk_ids)"
        ),
        [
            {
                "snapshot_id": snapshot_id,
                "prev_snapshot_id": prev_snapshot_id,
                "query_id": d.query_id,
                "gold_doc_id": d.gold_doc_id,
                "gold_chunk_id": d.gold_chunk_id,
                "old_ann_rank": d.old_ann_rank,
                "new_ann_rank": d.new_ann_rank,
                "old_exact_rank": d.old_exact_rank,
                "new_exact_rank": d.new_exact_rank,
                "cause": d.cause,
                "culprit_batch_id": d.culprit_batch_id,
                "culprit_chunk_ids": d.culprit_chunk_ids,
            }
            for d in displacements
        ],
    )
