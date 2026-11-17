import psycopg
from fastapi import APIRouter, HTTPException

from app.config import settings
from app.db.schema import apply_schema, parse_database_url

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/reset")
def reset_database() -> dict:
    if settings.env != "dev":
        raise HTTPException(status_code=403, detail="admin reset is only allowed when ENV=dev")
    conn = psycopg.connect(**parse_database_url(settings.database_url), autocommit=True)
    try:
        apply_schema(conn, reset=True)
    finally:
        conn.close()
    return {"status": "reset"}
