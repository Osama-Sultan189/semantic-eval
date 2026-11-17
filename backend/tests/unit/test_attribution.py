from app.diagnostics.attribution import classify_cause, culprit_chunks, is_regression


def test_is_regression_true_when_rank_drops():
    assert is_regression(2, 5) is True


def test_is_regression_true_when_newly_absent():
    assert is_regression(2, None) is True


def test_is_regression_false_when_rank_improves_or_stable():
    assert is_regression(5, 2) is False
    assert is_regression(3, 3) is False


def test_classify_cause_index_when_exact_rank_unchanged():
    cause = classify_cause(
        old_ann_rank=2,
        new_ann_rank=None,
        old_exact_rank=3,
        new_exact_rank=3,
        was_stale_win=False,
        is_stale_win=False,
    )
    assert cause == "index"


def test_classify_cause_content_when_both_drop_by_same_amount():
    cause = classify_cause(
        old_ann_rank=2,
        new_ann_rank=5,
        old_exact_rank=2,
        new_exact_rank=5,
        was_stale_win=False,
        is_stale_win=False,
    )
    assert cause == "content"


def test_classify_cause_both_when_ann_drops_far_more_than_exact():
    cause = classify_cause(
        old_ann_rank=1,
        new_ann_rank=None,
        old_exact_rank=1,
        new_exact_rank=3,
        was_stale_win=False,
        is_stale_win=False,
    )
    assert cause == "both"


def test_classify_cause_stale_version_takes_priority():
    cause = classify_cause(
        old_ann_rank=1,
        new_ann_rank=2,
        old_exact_rank=1,
        new_exact_rank=1,
        was_stale_win=False,
        is_stale_win=True,
    )
    assert cause == "stale_version"


def test_culprit_chunks_finds_newly_inserted_chunk_above_gold():
    old_top10 = ["a", "b", "gold"]
    new_top10 = ["x", "a", "gold"]
    culprits = culprit_chunks(old_top10, 3, new_top10, 3)
    assert culprits == ["x"]


def test_culprit_chunks_when_gold_falls_out_of_top10():
    old_top10 = ["a", "gold"]
    new_top10 = ["x", "y", "z"]
    culprits = culprit_chunks(old_top10, 2, new_top10, None)
    assert culprits == ["x", "y", "z"]


def test_culprit_chunks_ignores_chunks_already_above_gold_before():
    old_top10 = ["a", "b", "gold"]
    new_top10 = ["a", "b", "gold"]
    culprits = culprit_chunks(old_top10, 3, new_top10, 3)
    assert culprits == []
