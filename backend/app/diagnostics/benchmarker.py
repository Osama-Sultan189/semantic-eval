"""Run every gold query through both ANN and exact search and score it."""

from dataclasses import dataclass

import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.db.search import SearchHit, ann_search_batch, exact_search_batch
from app.diagnostics.metrics import gold_rank, hit_at_k, mrr_at_k, stale_win


@dataclass(frozen=True)
class QueryResult:
    query_id: str
    ann_hits: list[SearchHit]
    exact_hits: list[SearchHit]
    ann_gold_rank: int | None
    exact_gold_rank: int | None
    ann_stale_win: bool


@dataclass(frozen=True)
class BenchmarkResult:
    per_query: list[QueryResult]
    mrr_at_10_ann: float
    mrr_at_10_exact: float
    hit_at_10_ann: float
    hit_at_10_exact: float
    stale_wins_count: int


def _load_gold_queries(conn: Connection) -> list[tuple[str, np.ndarray]]:
    rows = conn.execute(text("SELECT id, embedding FROM gold_queries ORDER BY id")).all()
    return [(r.id, r.embedding) for r in rows]


def _load_qrels(conn: Connection) -> dict[str, set[str]]:
    rows = conn.execute(text("SELECT query_id, doc_id FROM gold_qrels")).all()
    out: dict[str, set[str]] = {}
    for r in rows:
        out.setdefault(r.query_id, set()).add(r.doc_id)
    return out


def run_benchmark(conn: Connection, *, k: int = 10) -> BenchmarkResult:
    queries = _load_gold_queries(conn)
    qrels = _load_qrels(conn)

    ann_results = ann_search_batch(conn, queries, k=k)
    exact_results = exact_search_batch(conn, queries, k=k)

    per_query: list[QueryResult] = []
    for query_id, _ in queries:
        relevant = qrels.get(query_id, set())
        ann_hits = ann_results[query_id]
        exact_hits = exact_results[query_id]

        ann_rank = gold_rank([(h.doc_id, h.is_current) for h in ann_hits], relevant)
        exact_rank = gold_rank([(h.doc_id, h.is_current) for h in exact_hits], relevant)
        is_stale_win = stale_win([(h.doc_id, h.is_current) for h in ann_hits], relevant)

        per_query.append(
            QueryResult(
                query_id=query_id,
                ann_hits=ann_hits,
                exact_hits=exact_hits,
                ann_gold_rank=ann_rank,
                exact_gold_rank=exact_rank,
                ann_stale_win=is_stale_win,
            )
        )

    n = len(per_query) or 1
    return BenchmarkResult(
        per_query=per_query,
        mrr_at_10_ann=sum(mrr_at_k(r.ann_gold_rank) for r in per_query) / n,
        mrr_at_10_exact=sum(mrr_at_k(r.exact_gold_rank) for r in per_query) / n,
        hit_at_10_ann=sum(hit_at_k(r.ann_gold_rank) for r in per_query) / n,
        hit_at_10_exact=sum(hit_at_k(r.exact_gold_rank) for r in per_query) / n,
        stale_wins_count=sum(1 for r in per_query if r.ann_stale_win),
    )


def persist_eval_results(conn: Connection, snapshot_id: int, per_query: list[QueryResult]) -> None:
    if not per_query:
        return
    conn.execute(
        text(
            "INSERT INTO eval_results "
            "(snapshot_id, query_id, ann_gold_rank, exact_gold_rank, "
            "ann_top10, exact_top10, stale_win) "
            "VALUES (:snapshot_id, :query_id, :ann_gold_rank, :exact_gold_rank, "
            ":ann_top10, :exact_top10, :stale_win)"
        ),
        [
            {
                "snapshot_id": snapshot_id,
                "query_id": r.query_id,
                "ann_gold_rank": r.ann_gold_rank,
                "exact_gold_rank": r.exact_gold_rank,
                "ann_top10": [h.chunk_id for h in r.ann_hits],
                "exact_top10": [h.chunk_id for h in r.exact_hits],
                "stale_win": r.ann_stale_win,
            }
            for r in per_query
        ],
    )
