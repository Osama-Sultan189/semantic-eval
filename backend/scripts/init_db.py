"""Create the app and test databases, enable pgvector, and apply schema.sql.

Idempotent: safe to run repeatedly. Use --reset to drop and recreate the
schema in both databases.
"""

import argparse
import sys

import psycopg

from app.config import settings
from app.db.schema import VectorExtensionUnavailable, apply_schema, parse_database_url

INSTALL_HINT = (
    "  macOS:          brew install postgresql@16 pgvector\n"
    "  Ubuntu/Debian:  sudo apt install postgresql-16 postgresql-16-pgvector\n"
    "  Windows:        install via the EDB installer, then build pgvector per its README\n"
    "                  (nmake /F Makefile.win)\n"
)


def _connect(database_url: str, dbname: str) -> psycopg.Connection:
    info = parse_database_url(database_url, dbname)
    try:
        return psycopg.connect(**info, autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as exc:
        print(
            f"ERROR: could not reach Postgres at {info['host']}:{info['port']} "
            f"as '{info['user']}'.\n  {exc}\n\n"
            f"Make sure PostgreSQL is installed and running locally:\n{INSTALL_HINT}",
            file=sys.stderr,
        )
        sys.exit(1)


def _database_exists(conn: psycopg.Connection, dbname: str) -> bool:
    row = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,)).fetchone()
    return row is not None


def _create_database_if_missing(maint_conn: psycopg.Connection, dbname: str) -> None:
    if _database_exists(maint_conn, dbname):
        print(f"  database '{dbname}' already exists")
        return
    maint_conn.execute(f'CREATE DATABASE "{dbname}"')
    print(f"  created database '{dbname}'")


def init_database(database_url: str, label: str, reset: bool) -> None:
    dbname = parse_database_url(database_url)["dbname"]
    print(f"[{label}] target database: {dbname}")

    maint_conn = _connect(database_url, dbname="postgres")
    _create_database_if_missing(maint_conn, dbname)
    maint_conn.close()

    conn = _connect(database_url, dbname=dbname)
    try:
        apply_schema(conn, reset=reset)
    except VectorExtensionUnavailable as exc:
        print(
            f"ERROR: {exc}.\n"
            f"Install pgvector for your Postgres version, then retry:\n{INSTALL_HINT}",
            file=sys.stderr,
        )
        sys.exit(1)
    finally:
        conn.close()
    print(f"[{label}] schema applied")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="drop and recreate the schema")
    args = parser.parse_args()

    init_database(settings.database_url, "app", reset=args.reset)
    if settings.test_database_url:
        init_database(settings.test_database_url, "test", reset=args.reset)
    else:
        print("[test] TEST_DATABASE_URL not set, skipping test database")


if __name__ == "__main__":
    main()
