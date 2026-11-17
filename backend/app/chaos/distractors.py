"""Distractor chaos: synthetic chunks whose *meaning* matches a gold query
but whose content is wrong, so they can displace the real answer in dense
retrieval. Keyword-stuffing alone wouldn't fool an embedding model; putting
the query's own meaning into the distractor text does.
"""

import random

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import settings
from app.ingest.datasets import Document
from app.ingest.pipeline import ChunkRecord, ingest_documents

DEFAULT_N_QUERIES = 60
DEFAULT_K_PER_QUERY = 3


def _gold_queries(conn: Connection) -> list[tuple[str, str]]:
    rows = conn.execute(text("SELECT id, text FROM gold_queries ORDER BY id")).all()
    return [(r.id, r.text) for r in rows]


def _non_relevant_sentences(
    conn: Connection, query_id: str, rng: random.Random, count: int
) -> list[str]:
    """Sample sentence fragments from baseline chunks NOT relevant to this query."""
    rows = conn.execute(
        text(
            "SELECT dc.content FROM document_chunks dc "
            "JOIN batches b ON b.id = dc.batch_id "
            "WHERE b.kind = 'baseline' AND dc.doc_id NOT IN ("
            "  SELECT doc_id FROM gold_qrels WHERE query_id = :query_id"
            ") ORDER BY dc.id"
        ),
        {"query_id": query_id},
    ).all()
    if not rows:
        return []
    sampled = rng.sample(rows, min(count, len(rows)))
    fragments = []
    for row in sampled:
        sentences = [s.strip() for s in row.content.split(". ") if s.strip()]
        if sentences:
            fragments.append(rng.choice(sentences).rstrip(".") + ".")
    return fragments


def _key_phrases(query_text: str, rng: random.Random) -> str:
    words = [w for w in query_text.split() if len(w) > 3]
    if len(words) <= 4:
        return query_text
    rng.shuffle(words)
    return " ".join(words[:6])


def _faq_item(
    query_id: str, query_text: str, item_idx: int, rng: random.Random, conn: Connection
) -> Document:
    answer = (
        " ".join(_non_relevant_sentences(conn, query_id, rng, 3))
        or "No relevant information was found."
    )
    return Document(
        doc_id=f"distractor-{query_id}-{item_idx}", title="", text=f"Q: {query_text}\nA: {answer}"
    )


def _paraphrase_item(
    query_id: str, query_text: str, item_idx: int, rng: random.Random, conn: Connection
) -> Document:
    body = (
        " ".join(_non_relevant_sentences(conn, query_id, rng, 2))
        or "This passage does not answer the question."
    )
    phrases = _key_phrases(query_text, rng)
    return Document(
        doc_id=f"distractor-{query_id}-{item_idx}", title="", text=f"Regarding {phrases}: {body}"
    )


def generate_distractor_documents(
    conn: Connection,
    *,
    n_queries: int = DEFAULT_N_QUERIES,
    k_per_query: int = DEFAULT_K_PER_QUERY,
    seed: int,
) -> list[Document]:
    rng = random.Random(seed)
    queries = sorted(_gold_queries(conn), key=lambda q: q[0])
    if len(queries) > n_queries:
        queries = rng.sample(queries, n_queries)

    docs: list[Document] = []
    for query_id, query_text in queries:
        for item_idx in range(k_per_query):
            builder = _faq_item if item_idx % 2 == 0 else _paraphrase_item
            docs.append(builder(query_id, query_text, item_idx, rng, conn))
    return docs


def inject_distractors(
    conn: Connection,
    *,
    n_queries: int = DEFAULT_N_QUERIES,
    k_per_query: int = DEFAULT_K_PER_QUERY,
    seed: int | None = None,
) -> tuple[int, list[ChunkRecord]]:
    seed = settings.seed if seed is None else seed
    docs = generate_distractor_documents(
        conn, n_queries=n_queries, k_per_query=k_per_query, seed=seed
    )
    params = {"n_queries": n_queries, "k_per_query": k_per_query, "seed": seed}
    return ingest_documents(conn, docs, name=f"distractor-{seed}", kind="distractor", params=params)
