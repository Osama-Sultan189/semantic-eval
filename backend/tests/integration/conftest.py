from collections.abc import Iterator

import psycopg
import pytest
from sqlalchemy.engine import Connection

from app.config import settings
from app.db.schema import apply_schema, parse_database_url
from app.db.session import make_engine


@pytest.fixture(scope="session")
def test_database_url() -> str:
    if not settings.test_database_url:
        pytest.skip("TEST_DATABASE_URL is not set; skipping integration tests")
    return settings.test_database_url


@pytest.fixture(scope="session", autouse=True)
def _reset_schema(test_database_url: str) -> None:
    conn = psycopg.connect(**parse_database_url(test_database_url), autocommit=True)
    try:
        apply_schema(conn, reset=True)
    finally:
        conn.close()


@pytest.fixture()
def db_connection(test_database_url: str) -> Iterator[Connection]:
    engine = make_engine(test_database_url)
    try:
        with engine.connect() as conn:
            yield conn
    finally:
        engine.dispose()
