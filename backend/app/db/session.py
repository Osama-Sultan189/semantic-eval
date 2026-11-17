from collections.abc import Iterator
from contextlib import contextmanager

from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.adapt import Loader
from psycopg.pq import Format
from psycopg.types import TypeInfo
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Connection, Engine

from app.config import settings


def _register_numpy_vector_loader(conn) -> None:
    """pgvector's own loader hands back a `Vector` wrapper on read, not a
    numpy array - override it (for both wire formats) so reads come back
    as plain numpy arrays, matching what we write."""
    info = TypeInfo.fetch(conn, "vector")

    class NumpyVectorLoader(Loader):
        format = Format.TEXT

        def load(self, data):
            if isinstance(data, memoryview):
                data = data.tobytes()
            return Vector.from_text(data.decode("utf8")).to_numpy()

    class NumpyVectorBinaryLoader(NumpyVectorLoader):
        format = Format.BINARY

        def load(self, data):
            return Vector.from_binary(data).to_numpy()

    conn.adapters.register_loader(info.oid, NumpyVectorLoader)
    conn.adapters.register_loader(info.oid, NumpyVectorBinaryLoader)


def make_engine(database_url: str) -> Engine:
    """Build an engine that can bind/read numpy arrays against vector columns.

    Exposed (rather than inlined below) so the integration test suite can
    point an identically-configured engine at TEST_DATABASE_URL.
    """
    new_engine = create_engine(database_url, pool_pre_ping=True, future=True)

    @event.listens_for(new_engine, "connect")
    def _register_vector_type(dbapi_connection, _connection_record) -> None:
        register_vector(dbapi_connection)
        _register_numpy_vector_loader(dbapi_connection)

    return new_engine


engine = make_engine(settings.database_url)


@contextmanager
def get_connection() -> Iterator[Connection]:
    with engine.connect() as conn:
        yield conn
