from collections.abc import Iterator
from contextlib import contextmanager

from pgvector.psycopg import register_vector
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Connection, Engine

from app.config import settings


def make_engine(database_url: str) -> Engine:
    """Build an engine that can bind/read numpy arrays against vector columns.

    Exposed (rather than inlined below) so the integration test suite can
    point an identically-configured engine at TEST_DATABASE_URL.
    """
    new_engine = create_engine(database_url, pool_pre_ping=True, future=True)

    @event.listens_for(new_engine, "connect")
    def _register_vector_type(dbapi_connection, _connection_record) -> None:
        register_vector(dbapi_connection)

    return new_engine


engine = make_engine(settings.database_url)


@contextmanager
def get_connection() -> Iterator[Connection]:
    with engine.connect() as conn:
        yield conn
