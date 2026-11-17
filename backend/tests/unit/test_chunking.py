from app.ingest.chunking import chunk_document
from app.ingest.datasets import Document


def test_chunk_document_prepends_title_to_first_chunk():
    doc = Document(doc_id="d1", title="A Title", text="word " * 10)
    chunks = chunk_document(doc, version=1)
    assert chunks[0].id == "d1::v1::c0"
    assert chunks[0].content.startswith("A Title")


def test_chunk_document_splits_long_text_with_stable_ids():
    doc = Document(doc_id="d2", title="", text="word " * 1000)
    chunks = chunk_document(doc, version=2)
    assert len(chunks) > 1
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.doc_id == "d2" and c.version == 2 for c in chunks)
    assert [c.id for c in chunks] == [f"d2::v2::c{i}" for i in range(len(chunks))]
