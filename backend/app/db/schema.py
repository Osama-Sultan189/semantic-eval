"""Schema application shared by scripts/init_db.py, the admin reset endpoint,
and the integration test fixture."""

from urllib.parse import urlparse

import psycopg

from app.config import REPO_ROOT

SCHEMA_PATH = REPO_ROOT / "backend" / "app" / "db" / "schema.sql"


class VectorExtensionUnavailable(RuntimeError):
    pass


def parse_database_url(database_url: str, dbname: str | None = None) -> dict:
    """SQLAlchemy-style URL -> kwargs for psycopg.connect()."""
    url = database_url.replace("postgresql+psycopg://", "postgresql://")
    parsed = urlparse(url)
    return {
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 5432,
        "user": parsed.username or "postgres",
        "password": parsed.password or "",
        "dbname": dbname or (parsed.path.lstrip("/") or "postgres"),
    }


def ensure_vector_extension(conn: psycopg.Connection) -> None:
    available = conn.execute(
        "SELECT 1 FROM pg_available_extensions WHERE name = 'vector'"
    ).fetchone()
    if available is None:
        raise VectorExtensionUnavailable(
            "the 'vector' extension is not available to this Postgres server"
        )
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")


def _statements(sql_text: str) -> list[str]:
    # Comment lines can contain semicolons of their own (e.g. prose like
    # "a batch; chaos batches are first-class"), so strip full-line
    # comments *before* splitting on ';' - splitting first would cut
    # mid-comment and feed the remainder to Postgres as SQL.
    code_lines = [line for line in sql_text.splitlines() if not line.strip().startswith("--")]
    return [s.strip() for s in "\n".join(code_lines).split(";") if s.strip()]


def apply_schema(conn: psycopg.Connection, *, reset: bool = False) -> None:
    if reset:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    ensure_vector_extension(conn)
    for statement in _statements(SCHEMA_PATH.read_text()):
        conn.execute(statement)
