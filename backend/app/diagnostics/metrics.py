"""Pure retrieval metrics. No DB, no I/O - everything here is unit-testable
with plain tuples of (doc_id, is_current).
"""


def gold_rank(top10: list[tuple[str, bool]], relevant_doc_ids: set[str]) -> int | None:
    """1-based rank of the first *current* relevant chunk, or None if absent."""
    for idx, (doc_id, is_current) in enumerate(top10):
        if is_current and doc_id in relevant_doc_ids:
            return idx + 1
    return None


def stale_win(top10: list[tuple[str, bool]], relevant_doc_ids: set[str]) -> bool:
    """True if a non-current version of a relevant doc outranks the first
    current relevant chunk, or the current one is absent from the top-10
    while a stale one is present."""
    first_current: int | None = None
    first_stale: int | None = None
    for idx, (doc_id, is_current) in enumerate(top10):
        if doc_id not in relevant_doc_ids:
            continue
        if is_current and first_current is None:
            first_current = idx
        elif not is_current and first_stale is None:
            first_stale = idx
    if first_stale is None:
        return False
    return first_current is None or first_stale < first_current


def mrr_at_k(rank: int | None) -> float:
    """Reciprocal rank for one query; 0.0 if absent from the top-k."""
    return 1.0 / rank if rank is not None else 0.0


def hit_at_k(rank: int | None) -> float:
    """1.0 if present in the top-k for one query, else 0.0."""
    return 1.0 if rank is not None else 0.0


def recall_at_k(ann_ids: list[str], exact_ids: list[str], k: int = 10) -> float:
    """Fraction of the top-k exact results also present in the ANN top-k."""
    overlap = set(ann_ids[:k]) & set(exact_ids[:k])
    return len(overlap) / k
