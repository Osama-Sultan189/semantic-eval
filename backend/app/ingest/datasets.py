"""BEIR dataset loading with local on-disk caching.

SciFact supplies the baseline corpus, gold queries and qrels. FiQA supplies
an out-of-domain corpus used for the distribution-shift chaos scenario.
Both are loaded through the `datasets` library's own HF Hub caching plus a
small parquet cache of our own, so repeated runs don't re-download or
re-parse.
"""

import random
from dataclasses import dataclass

import pandas as pd
from datasets import load_dataset

from app.config import settings


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    text: str


@dataclass(frozen=True)
class GoldQuery:
    query_id: str
    text: str
    relevant_doc_ids: tuple[str, ...]


def _cache_path(name: str) -> str:
    settings.cache_dir.mkdir(parents=True, exist_ok=True)
    return str(settings.cache_dir / f"{name}.parquet")


def _load_cached_dataframe(cache_name: str, loader) -> pd.DataFrame:
    path = _cache_path(cache_name)
    try:
        return pd.read_parquet(path)
    except FileNotFoundError:
        df = loader()
        df.to_parquet(path)
        return df


def load_scifact_corpus() -> list[Document]:
    df = _load_cached_dataframe(
        "scifact_corpus",
        lambda: (
            load_dataset("BeIR/scifact", "corpus", split="corpus")
            .to_pandas()
            .rename(columns={"_id": "id"})
        ),
    )
    # pandas.itertuples() renames leading-underscore column names (like the
    # raw "_id") to positional placeholders, so columns are normalized to
    # "id" above rather than read as "_id" here.
    return [Document(doc_id=str(r.id), title=r.title, text=r.text) for r in df.itertuples()]


def load_scifact_gold_queries(limit: int, seed: int) -> list[GoldQuery]:
    """All SciFact test queries with >=1 relevant doc, seeded-sampled down to `limit`."""
    queries_df = _load_cached_dataframe(
        "scifact_queries",
        lambda: (
            load_dataset("BeIR/scifact", "queries", split="queries")
            .to_pandas()
            .rename(columns={"_id": "id"})
        ),
    )
    qrels_df = _load_cached_dataframe(
        "scifact_qrels_test",
        lambda: (
            load_dataset("BeIR/scifact-qrels", split="test")
            .to_pandas()
            .rename(columns={"query-id": "query_id", "corpus-id": "corpus_id"})
        ),
    )

    relevant_by_query: dict[str, list[str]] = {}
    for row in qrels_df.itertuples():
        relevant_by_query.setdefault(str(row.query_id), []).append(str(row.corpus_id))

    queries_text = {str(r.id): r.text for r in queries_df.itertuples()}

    candidates = [
        GoldQuery(query_id=qid, text=queries_text[qid], relevant_doc_ids=tuple(doc_ids))
        for qid, doc_ids in relevant_by_query.items()
        if qid in queries_text and doc_ids
    ]
    candidates.sort(key=lambda q: q.query_id)  # stable order before seeded sampling

    rng = random.Random(seed)
    if len(candidates) > limit:
        candidates = rng.sample(candidates, limit)
    return candidates


def load_fiqa_corpus_sample(size: int, seed: int) -> list[Document]:
    df = _load_cached_dataframe(
        "fiqa_corpus",
        lambda: (
            load_dataset("BeIR/fiqa", "corpus", split="corpus")
            .to_pandas()
            .rename(columns={"_id": "id"})
        ),
    )
    docs = [Document(doc_id=str(r.id), title=r.title, text=r.text) for r in df.itertuples()]
    docs.sort(key=lambda d: d.doc_id)  # stable order before seeded sampling
    rng = random.Random(seed)
    if len(docs) > size:
        docs = rng.sample(docs, size)
    return docs
