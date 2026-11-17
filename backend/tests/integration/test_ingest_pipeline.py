from sqlalchemy import text

from app.ingest.datasets import Document
from app.ingest.pipeline import ingest_documents


def test_ingest_documents_round_trip(db_connection):
    docs = [
        Document(
            doc_id="synthetic-1", title="Title One", text="A short synthetic abstract about cats."
        ),
        Document(
            doc_id="synthetic-2", title="Title Two", text="A short synthetic abstract about dogs."
        ),
    ]
    batch_id, records = ingest_documents(
        db_connection, docs, name="unit-fixture", kind="baseline", params={"n": 2}
    )
    db_connection.commit()

    assert batch_id > 0
    assert len(records) == 2
    assert all(r.embedding.shape == (384,) for r in records)
    assert records[0].id == "synthetic-1::v1::c0"

    row = db_connection.execute(
        text("SELECT chunk_count FROM batches WHERE id = :id"), {"id": batch_id}
    ).one()
    assert row.chunk_count == 2
