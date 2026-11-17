-- Single source of truth for the database schema.
-- Applied by backend/scripts/init_db.py, which runs this idempotently
-- (every statement is IF NOT EXISTS / safe to re-run).

CREATE EXTENSION IF NOT EXISTS vector;
