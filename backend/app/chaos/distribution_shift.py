"""Distribution-shift chaos: ingest out-of-domain FiQA content without
reindexing, so the ivfflat index's centroids (trained on SciFact only) go
stale relative to where the new data actually lands in embedding space.
"""

from sqlalchemy.engine import Connection

from app.config import settings
from app.ingest.datasets import load_fiqa_corpus_sample
from app.ingest.pipeline import ChunkRecord, ingest_documents


def inject_distribution_shift(
    conn: Connection, *, size: int | None = None, seed: int | None = None
) -> tuple[int, list[ChunkRecord]]:
    size = settings.shift_batch_size if size is None else size
    seed = settings.seed if seed is None else seed
    docs = load_fiqa_corpus_sample(size, seed)
    return ingest_documents(
        conn, docs, name=f"shift-{seed}", kind="shift", params={"size": size, "seed": seed}
    )
