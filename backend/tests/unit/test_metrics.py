from app.diagnostics.metrics import gold_rank, hit_at_k, mrr_at_k, recall_at_k, stale_win


def test_gold_rank_finds_first_current_relevant():
    top10 = [("other", True), ("gold", True), ("other2", True)]
    assert gold_rank(top10, {"gold"}) == 2


def test_gold_rank_ignores_non_current_versions():
    top10 = [("gold", False), ("gold", True)]
    assert gold_rank(top10, {"gold"}) == 2


def test_gold_rank_absent_returns_none():
    top10 = [("a", True), ("b", True)]
    assert gold_rank(top10, {"gold"}) is None


def test_stale_win_true_when_stale_outranks_current():
    top10 = [("gold", False), ("gold", True)]
    assert stale_win(top10, {"gold"}) is True


def test_stale_win_false_when_current_outranks_stale():
    top10 = [("gold", True), ("gold", False)]
    assert stale_win(top10, {"gold"}) is False


def test_stale_win_true_when_current_absent_but_stale_present():
    top10 = [("gold", False)]
    assert stale_win(top10, {"gold"}) is True


def test_stale_win_false_when_no_relevant_doc_present():
    top10 = [("other", True)]
    assert stale_win(top10, {"gold"}) is False


def test_mrr_at_k_reciprocal_rank():
    assert mrr_at_k(1) == 1.0
    assert mrr_at_k(4) == 0.25
    assert mrr_at_k(None) == 0.0


def test_hit_at_k():
    assert hit_at_k(5) == 1.0
    assert hit_at_k(None) == 0.0


def test_recall_at_k_full_overlap():
    ids = [f"c{i}" for i in range(10)]
    assert recall_at_k(ids, ids, k=10) == 1.0


def test_recall_at_k_partial_overlap():
    ann = [f"c{i}" for i in range(10)]
    exact = [f"c{i}" for i in range(5, 15)]
    assert recall_at_k(ann, exact, k=10) == 0.5
