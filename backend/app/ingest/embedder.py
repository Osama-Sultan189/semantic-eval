"""Embedding via BAAI/bge-small-en-v1.5, with .npy caching keyed by content hash."""

import hashlib
from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer

from app.config import settings

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    return SentenceTransformer(settings.embedding_model, device=settings.embedding_device)


def embed_passages(texts: list[str]) -> np.ndarray:
    if not texts:
        return np.empty((0, settings.embedding_dim), dtype=np.float32)
    return np.asarray(
        _model().encode(
            texts,
            batch_size=settings.embedding_batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        ),
        dtype=np.float32,
    )


def embed_queries(texts: list[str]) -> np.ndarray:
    if not texts:
        return np.empty((0, settings.embedding_dim), dtype=np.float32)
    prefixed = [QUERY_PREFIX + t for t in texts]
    return np.asarray(
        _model().encode(
            prefixed,
            batch_size=settings.embedding_batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        ),
        dtype=np.float32,
    )


def _cache_path(namespace: str, texts: list[str]):
    digest = hashlib.sha256("\x00".join(texts).encode("utf-8")).hexdigest()[:16]
    model_tag = settings.embedding_model.replace("/", "_")
    key = (
        f"emb_{namespace}_{model_tag}_{settings.chunk_tokens}_{settings.chunk_overlap}_{digest}.npy"
    )
    return settings.cache_dir / key


def embed_passages_cached(namespace: str, texts: list[str]) -> np.ndarray:
    """Cache passage embeddings on disk, keyed by dataset namespace + model +
    chunk config + text hash."""
    if not texts:
        return np.empty((0, settings.embedding_dim), dtype=np.float32)
    path = _cache_path(namespace, texts)
    if path.exists():
        return np.load(path)
    settings.cache_dir.mkdir(parents=True, exist_ok=True)
    embeddings = embed_passages(texts)
    np.save(path, embeddings)
    return embeddings
