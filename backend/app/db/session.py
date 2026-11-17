from collections.abc import Iterator
from contextlib import contextmanager

from pgvector.psycopg import register_vector
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Connection

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)


@event.listens_for(engine, "connect")
def _register_vector_type(dbapi_connection, _connection_record) -> None:
    # Lets us bind/read numpy arrays directly against vector columns.
    register_vector(dbapi_connection)


@contextmanager
def get_connection() -> Iterator[Connection]:
    with engine.connect() as conn:
        yield conn
