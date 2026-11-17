"""Token-aware chunking using the embedding model's own tokenizer."""

from dataclasses import dataclass
from functools import lru_cache

from transformers import AutoTokenizer

from app.config import settings
from app.ingest.datasets import Document


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    version: int
    chunk_index: int
    content: str


@lru_cache(maxsize=1)
def _tokenizer():
    return AutoTokenizer.from_pretrained(settings.embedding_model)


def chunk_document(doc: Document, version: int = 1) -> list[Chunk]:
    tok = _tokenizer()
    token_ids = tok.encode(doc.text, add_special_tokens=False)
    if not token_ids:
        token_ids = tok.encode(doc.title or "", add_special_tokens=False)

    window = settings.chunk_tokens
    stride = max(window - settings.chunk_overlap, 1)

    spans: list[tuple[int, int]] = []
    start = 0
    while True:
        end = min(start + window, len(token_ids))
        spans.append((start, end))
        if end == len(token_ids):
            break
        start += stride

    chunks = []
    for idx, (start, end) in enumerate(spans):
        text = tok.decode(token_ids[start:end], skip_special_tokens=True)
        if idx == 0 and doc.title:
            text = f"{doc.title}\n\n{text}"
        chunks.append(
            Chunk(
                id=f"{doc.doc_id}::v{version}::c{idx}",
                doc_id=doc.doc_id,
                version=version,
                chunk_index=idx,
                content=text,
            )
        )
    return chunks
