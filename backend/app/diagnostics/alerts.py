"""Alert creation and resolution, shared across the diagnostic engines."""

import json

from sqlalchemy import text
from sqlalchemy.engine import Connection


def create_alert(
    conn: Connection,
    *,
    snapshot_id: int,
    type_: str,
    severity: str,
    message: str,
    details: dict | None = None,
) -> None:
    conn.execute(
        text(
            "INSERT INTO alerts (snapshot_id, type, severity, message, details) "
            "VALUES (:snapshot_id, :type, :severity, :message, CAST(:details AS jsonb))"
        ),
        {
            "snapshot_id": snapshot_id,
            "type": type_,
            "severity": severity,
            "message": message,
            "details": json.dumps(details or {}),
        },
    )


def resolve_open_alerts(conn: Connection, *, type_: str) -> int:
    result = conn.execute(
        text("UPDATE alerts SET resolved_at = now() WHERE type = :type AND resolved_at IS NULL"),
        {"type": type_},
    )
    return result.rowcount


def open_alerts(conn: Connection) -> list[dict]:
    rows = conn.execute(
        text(
            "SELECT id, snapshot_id, type, severity, message, details, created_at "
            "FROM alerts WHERE resolved_at IS NULL ORDER BY created_at DESC"
        )
    ).all()
    return [dict(r._mapping) for r in rows]
